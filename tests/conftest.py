import os

# Harus di-set sebelum `app` di-import: engine dan settings dibuat saat import.
# Environment variable selalu menang atas isi file .env.
os.environ["APP_ENV"] = "testing"
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
os.environ["SECRET_KEY"] = "test-secret-key-yang-panjangnya-lebih-dari-32-karakter"
os.environ["QUEUE_DRIVER"] = "sync"

import asyncio  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import pool  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine  # noqa: E402

from app.core import cache as _cache  # noqa: E402, F401  (tabel cache)
from app.core import queue as _queue  # noqa: E402, F401  (tabel jobs/failed_jobs)
from app.core.config import settings  # noqa: E402
from app.core.database import (  # noqa: E402
    Base,
    SessionLocal,
    enable_sqlite_foreign_keys,
)
from app.core.database import engine as app_engine  # noqa: E402
from app.core.discovery import import_models  # noqa: E402
from app.core.mail import mail  # noqa: E402
from app.core.queue import queue  # noqa: E402
from app.core.rate_limit import limiter  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def _isolate():
    # Semua request test datang dari "IP" yang sama; jangan sampai saling memengaruhi.
    limiter.reset()
    asyncio.run(_cache.cache.clear())  # driver memory (default saat test)
    # Email tidak pernah benar-benar dikirim saat test.
    mail.fake()
    yield
    mail.restore()
    queue.restore()


@pytest.fixture
def mail_fake():
    return mail.mailer()


@pytest.fixture
def session_factory(tmp_path):
    """Database SQLite sementara berisi semua tabel.

    SessionLocal global diarahkan ke database ini, sehingga kode yang membuka
    session sendiri (queue worker, task, perintah CLI) ikut memakainya.
    """
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{(tmp_path / 'test.db').as_posix()}", poolclass=pool.NullPool
    )
    enable_sqlite_foreign_keys(engine)
    import_models(settings.MODULES_PACKAGE)
    tables = [t for t in Base.metadata.sorted_tables if not t.name.startswith("test_")]

    async def create_tables():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all, tables=tables)

    asyncio.run(create_tables())
    SessionLocal.configure(bind=engine)
    yield SessionLocal
    SessionLocal.configure(bind=app_engine)


@pytest.fixture
def client(session_factory):
    with TestClient(app) as c:
        yield c
