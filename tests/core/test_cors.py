import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, settings
from app.main import create_app

FRONTEND = "http://localhost:5173"


def _preflight(client: TestClient, origin: str):
    return client.options(
        "/api/health",
        headers={"Origin": origin, "Access-Control-Request-Method": "GET"},
    )


def test_origins_parsed_from_comma_separated_string():
    parsed = Settings(_env_file=None, CORS_ORIGINS=" http://a.com/ , https://b.com ,")
    assert parsed.CORS_ORIGINS == ["http://a.com", "https://b.com"]


def test_cors_disabled_by_default(monkeypatch):
    monkeypatch.setattr(settings, "CORS_ORIGINS", [])
    response = _preflight(TestClient(create_app()), FRONTEND)
    assert "access-control-allow-origin" not in response.headers


def test_allowed_and_disallowed_origin(monkeypatch):
    monkeypatch.setattr(settings, "CORS_ORIGINS", [FRONTEND])
    client = TestClient(create_app())

    allowed = _preflight(client, FRONTEND)
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == FRONTEND

    blocked = _preflight(client, "https://situs-lain.com")
    assert "access-control-allow-origin" not in blocked.headers


def test_wildcard_with_credentials_is_rejected(monkeypatch):
    monkeypatch.setattr(settings, "CORS_ORIGINS", ["*"])
    monkeypatch.setattr(settings, "CORS_ALLOW_CREDENTIALS", True)
    with pytest.raises(RuntimeError, match="CORS_ALLOW_CREDENTIALS"):
        create_app()
