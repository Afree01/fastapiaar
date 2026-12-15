import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.core.exceptions import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    register_exception_handlers,
)


@pytest.fixture
def client():
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/not-found")
    def not_found():
        raise NotFoundError("Produk tidak ditemukan")

    @app.get("/default/{kind}")
    def default_message(kind: str):
        errors = {
            "bad": BadRequestError,
            "unauthorized": UnauthorizedError,
            "forbidden": ForbiddenError,
            "conflict": ConflictError,
        }
        raise errors[kind]()

    @app.get("/integrity")
    def integrity():
        raise IntegrityError("INSERT ...", {}, Exception("UNIQUE constraint failed: users.email"))

    @app.get("/crash")
    def crash():
        raise RuntimeError("rahasia internal")

    return TestClient(app, raise_server_exceptions=False)


def test_custom_message(client):
    response = client.get("/not-found")
    assert response.status_code == 404
    assert response.json() == {"detail": "Produk tidak ditemukan"}


@pytest.mark.parametrize(
    ("kind", "status_code", "detail"),
    [
        ("bad", 400, "Permintaan tidak valid"),
        ("unauthorized", 401, "Silakan login terlebih dahulu"),
        ("forbidden", 403, "Anda tidak memiliki akses"),
        ("conflict", 409, "Data bertentangan dengan data yang sudah ada"),
    ],
)
def test_default_messages(client, kind, status_code, detail):
    response = client.get(f"/default/{kind}")
    assert response.status_code == status_code
    assert response.json() == {"detail": detail}


def test_integrity_error_becomes_409_without_leaking_sql(client):
    response = client.get("/integrity")
    assert response.status_code == 409
    assert "UNIQUE" not in response.text


def test_unhandled_error_is_hidden(client):
    response = client.get("/crash")
    assert response.status_code == 500
    assert response.json() == {"detail": "Terjadi kesalahan pada server"}
    assert "rahasia" not in response.text
