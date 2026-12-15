import os

# Harus di-set sebelum `app` di-import: engine dan settings dibuat saat import.
# Environment variable selalu menang atas isi file .env.
os.environ["APP_ENV"] = "testing"
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
os.environ["SECRET_KEY"] = "test-secret-key-yang-panjangnya-lebih-dari-32-karakter"

import asyncio  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import pool  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.database import Base, enable_sqlite_foreign_keys, get_db  # noqa: E402
from app.core.discovery import import_models  # noqa: E402
from app.core.rate_limit import limiter  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    # Semua request test datang dari "IP" yang sama; jangan sampai saling memengaruhi.
    limiter.reset()


@pytest.fixture
def session_factory(tmp_path):
    """Database SQLite sementara berisi semua tabel modul aplikasi."""
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{(tmp_path / 'test.db').as_posix()}", poolclass=pool.NullPool
    )
    enable_sqlite_foreign_keys(engine)
    import_models(settings.MODULES_PACKAGE)
    app_tables = [t for t in Base.metadata.sorted_tables if not t.name.startswith("test_")]

    async def create_tables():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all, tables=app_tables)

    asyncio.run(create_tables())
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest.fixture
def client(session_factory):
    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
