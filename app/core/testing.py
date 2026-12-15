"""Plugin pytest: lingkungan test yang aman dan fixture siap pakai.

Aktifkan di tests/conftest.py (cukup satu baris ini):

    pytest_plugins = ["app.core.testing"]

Yang disediakan:
    - Lingkungan test: database in-memory, SECRET_KEY khusus test, queue sync,
      cache memory. Nilai ini selalu dipaksa, sehingga test tidak pernah menyentuh
      database atau server email sungguhan meskipun .env berisi konfigurasi production.
    - Setiap test: rate limiter dan cache dikosongkan, email dipalsukan.
    - Fixture:
        session_factory : database SQLite sementara berisi semua tabel
        client          : TestClient aplikasi yang memakai database tersebut
        mail_fake       : FakeMailer -> mail_fake.assert_sent(to=..., subject=...)
        queue_fake      : FakeQueue  -> queue_fake.assert_dispatched(task)
    - acting_as(client, user) : kirim request sebagai user tertentu (tanpa login)
"""

import os
import sys

if f"{__package__}.config" in sys.modules:
    raise RuntimeError(
        "Plugin testing harus dimuat sebelum aplikasi di-import. Pastikan tests/conftest.py "
        'hanya berisi `pytest_plugins = ["app.core.testing"]` di bagian atasnya.'
    )

os.environ.update(
    {
        "APP_ENV": "testing",
        "DATABASE_URL": "sqlite+aiosqlite:///:memory:",
        "SECRET_KEY": "kunci-khusus-test-yang-panjangnya-lebih-dari-32-karakter",
        "QUEUE_DRIVER": "sync",
        "CACHE_DRIVER": "memory",
    }
)

import asyncio  # noqa: E402
import importlib  # noqa: E402
from typing import Any  # noqa: E402

import pytest  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import pool  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine  # noqa: E402

from . import cache as _cache  # noqa: E402, F401  (mendaftarkan tabel cache)
from . import queue as _queue  # noqa: E402, F401  (mendaftarkan tabel jobs, failed_jobs)
from .cache import cache  # noqa: E402
from .config import settings  # noqa: E402
from .database import Base, SessionLocal, enable_sqlite_foreign_keys  # noqa: E402
from .database import engine as app_engine  # noqa: E402
from .discovery import import_models  # noqa: E402
from .mail import FakeMailer, mail  # noqa: E402
from .queue import FakeQueue, queue  # noqa: E402
from .rate_limit import limiter  # noqa: E402
from .security import create_access_token  # noqa: E402


def load_app() -> FastAPI:
    module, _, attribute = settings.APP_IMPORT.partition(":")
    return getattr(importlib.import_module(module), attribute)


def acting_as(client: TestClient, user: Any) -> TestClient:
    """Pasang access token untuk `user` (objek dengan .id, atau id-nya) di client."""
    user_id = getattr(user, "id", user)
    token, _ = create_access_token(user_id)
    client.headers["Authorization"] = f"Bearer {token}"
    return client


@pytest.fixture(autouse=True)
def _isolate():
    limiter.reset()  # semua request test datang dari "IP" yang sama
    asyncio.run(cache.clear())
    mail.fake()  # email tidak pernah benar-benar dikirim
    yield
    mail.restore()
    queue.restore()


@pytest.fixture
def mail_fake() -> FakeMailer:
    return mail.fake()


@pytest.fixture
def queue_fake():
    fake: FakeQueue = queue.fake()
    yield fake
    queue.restore()


@pytest.fixture
def session_factory(tmp_path):
    """Database SQLite sementara berisi semua tabel.

    SessionLocal global diarahkan ke database ini, sehingga semua kode (endpoint,
    task, factory, perintah CLI) otomatis memakainya.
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
    with TestClient(load_app()) as test_client:
        yield test_client
