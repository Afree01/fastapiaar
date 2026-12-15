"""Uji alur lengkap CLI di proyek sementara yang terisolasi:
make:module -> make:migration -> migrate -> endpoint bekerja -> migrate:rollback.
"""

import sys
from datetime import datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from typer.testing import CliRunner

from app.core.cli import create_cli
from app.core.config import settings
from app.core.database import Base, get_db
from app.core.discovery import register_routers
from app.core.exceptions import register_exception_handlers

PKG = "tmp_project_modules"
runner = CliRunner()


@pytest.fixture
def project(tmp_path, monkeypatch):
    pkg = tmp_path / PKG
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")

    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr(settings, "MODULES_PACKAGE", PKG)
    monkeypatch.setattr(settings, "MIGRATIONS_DIR", str(tmp_path / "migrations"))
    monkeypatch.setattr(
        settings, "DATABASE_URL", f"sqlite+aiosqlite:///{(tmp_path / 'test.db').as_posix()}"
    )

    yield tmp_path

    for name in [m for m in sys.modules if m == PKG or m.startswith(f"{PKG}.")]:
        del sys.modules[name]
    if "order_items" in Base.metadata.tables:
        Base.metadata.remove(Base.metadata.tables["order_items"])


def run(*args: str):
    return runner.invoke(create_cli(), list(args))


def test_full_flow(project):
    # make:module
    result = run("make:module", "OrderItem")
    assert result.exit_code == 0, result.output
    module_dir = project / PKG / "order_item"
    for name in ["__init__", "models", "schemas", "repository", "service", "router"]:
        assert (module_dir / f"{name}.py").exists()
    assert "/api/order-items" in result.output

    # Tidak boleh menimpa modul yang sudah ada
    result = run("make:module", "order_item")
    assert result.exit_code == 1
    assert "sudah ada" in result.output

    # make:migration (autogenerate)
    result = run("make:migration", "create order items table")
    assert result.exit_code == 0, result.output
    versions = list((project / "migrations" / "versions").glob("*.py"))
    assert len(versions) == 1
    assert versions[0].name.endswith("_create_order_items_table.py")
    migration_code = versions[0].read_text()
    assert "create_table" in migration_code
    # Tipe kustom ditulis sebagai tipe SQLAlchemy biasa, tanpa bergantung pada core
    assert "sa.DateTime(timezone=True)" in migration_code
    assert "app.core" not in migration_code

    # Masih ada migration pending -> ditolak dengan pesan jelas
    result = run("make:migration", "too early")
    assert result.exit_code == 1
    assert "manage.py migrate" in result.output

    # migrate
    assert "Pending" in run("migrate:status").output
    result = run("migrate")
    assert result.exit_code == 0, result.output
    assert "Migrated" in result.output
    assert "Tidak ada migration" in run("migrate").output
    assert "Ran" in run("migrate:status").output

    # Tanpa perubahan model -> tidak membuat file kosong
    result = run("make:migration", "nothing changed")
    assert result.exit_code == 0, result.output
    assert "Tidak ada perubahan" in result.output
    assert len(list((project / "migrations" / "versions").glob("*.py"))) == 1

    # Endpoint hasil generate benar-benar bekerja dengan tabel hasil migration
    engine = create_async_engine(settings.DATABASE_URL, poolclass=pool.NullPool)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app = FastAPI()
    register_exception_handlers(app)
    assert register_routers(app, PKG, prefix="/api") == ["order_item"]
    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as client:
        url = "/api/order-items"

        # store
        created = client.post(url, json={})
        assert created.status_code == 201
        body = created.json()
        assert body["id"] == 1
        assert body["created_at"] == body["updated_at"]
        assert datetime.fromisoformat(body["created_at"]).utcoffset() == timedelta(0)
        client.post(url, json={})
        client.post(url, json={})

        # index + pagination
        page1 = client.get(url, params={"per_page": 2}).json()
        assert [item["id"] for item in page1["data"]] == [1, 2]
        assert page1["meta"] == {"page": 1, "per_page": 2, "total": 3, "last_page": 2}
        page2 = client.get(url, params={"page": 2, "per_page": 2}).json()
        assert [item["id"] for item in page2["data"]] == [3]
        assert client.get(url, params={"per_page": 1000}).status_code == 422
        assert client.get(url, params={"page": 0}).status_code == 422

        # show, update, destroy
        assert client.get(f"{url}/1").json()["id"] == 1
        assert client.patch(f"{url}/1", json={}).status_code == 200
        assert client.delete(f"{url}/1").status_code == 204

        missing = client.get(f"{url}/1")
        assert missing.status_code == 404
        assert missing.json() == {"detail": "OrderItem tidak ditemukan"}
        assert client.patch(f"{url}/99", json={}).status_code == 404
        assert client.delete(f"{url}/99").status_code == 404
        assert client.get(url).json()["meta"]["total"] == 2

    # rollback
    result = run("migrate:rollback")
    assert result.exit_code == 0, result.output
    assert "Rolled back" in result.output
    assert "Pending" in run("migrate:status").output
    assert "Tidak ada migration untuk di-rollback" in run("migrate:rollback").output
