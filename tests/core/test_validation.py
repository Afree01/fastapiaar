from datetime import date
from typing import Annotated, Literal, get_args

import pytest
from fastapi import FastAPI, Query
from fastapi.testclient import TestClient
from pydantic import BaseModel, EmailStr, Field, field_validator
from pydantic_core.core_schema import ErrorType

from app.core.exceptions import register_exception_handlers
from app.core.validation import MESSAGES


class Payload(BaseModel):
    name: str = Field(min_length=3, max_length=10)
    email: EmailStr | None = None
    age: int | None = Field(default=None, ge=17)
    role: Literal["admin", "user"] = "user"
    tags: list[str] = Field(default_factory=list, max_length=2)
    birth_date: date | None = None
    password: str | None = None

    @field_validator("password")
    @classmethod
    def strong_password(cls, value: str | None) -> str | None:
        if value is not None and value.isalpha():
            raise ValueError("Password harus mengandung angka")
        return value


@pytest.fixture
def client():
    app = FastAPI()
    register_exception_handlers(app)

    @app.post("/items")
    def create(payload: Payload):
        return payload

    @app.get("/items")
    def index(page: Annotated[int, Query(ge=1)] = 1):
        return {"page": page}

    return TestClient(app)


def _messages(response) -> dict[str, str]:
    assert response.status_code == 422
    return {error["loc"][-1]: error["msg"] for error in response.json()["detail"]}


def test_missing_field(client):
    assert _messages(client.post("/items", json={})) == {"name": "Wajib diisi"}


@pytest.mark.parametrize(
    ("payload", "field", "message"),
    [
        ({"name": "ab"}, "name", "Minimal 3 karakter"),
        ({"name": "a" * 11}, "name", "Maksimal 10 karakter"),
        ({"name": 123}, "name", "Harus berupa teks"),
        ({"name": "Budi", "email": "bukan-email"}, "email", "Alamat email tidak valid"),
        ({"name": "Budi", "age": "abc"}, "age", "Harus berupa bilangan bulat"),
        ({"name": "Budi", "age": 10}, "age", "Harus lebih besar dari atau sama dengan 17"),
        ({"name": "Budi", "role": "guest"}, "role", "Harus salah satu dari: 'admin' atau 'user'"),
        ({"name": "Budi", "tags": ["a", "b", "c"]}, "tags", "Maksimal berisi 2 item"),
        ({"name": "Budi", "birth_date": "31-12-2000"}, "birth_date", "Format tanggal tidak valid"),
        ({"name": "Budi", "password": "rahasia"}, "password", "Password harus mengandung angka"),
    ],
)
def test_translated_messages(client, payload, field, message):
    assert _messages(client.post("/items", json=payload))[field].startswith(message)


def test_query_parameter(client):
    messages = _messages(client.get("/items", params={"page": 0}))
    assert messages["page"] == "Harus lebih besar dari atau sama dengan 1"


def test_invalid_json(client):
    response = client.post(
        "/items", content="{bukan json", headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422
    assert response.json()["detail"][0]["msg"] == "Format JSON tidak valid"


def test_response_keeps_fastapi_structure(client):
    error = client.post("/items", json={"name": "ab"}).json()["detail"][0]
    assert error["type"] == "string_too_short"
    assert error["loc"] == ["body", "name"]
    assert error["ctx"] == {"min_length": 3}


def test_all_message_keys_are_real_pydantic_error_types():
    unknown = set(MESSAGES) - set(get_args(ErrorType))
    assert not unknown, f"Bukan jenis error Pydantic: {unknown}"
