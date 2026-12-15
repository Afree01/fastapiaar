import pytest

from app.core import security
from app.core.config import settings


def test_hash_and_verify_password():
    hashed = security.hash_password("rahasia123")

    assert hashed != "rahasia123"
    assert security.verify_password("rahasia123", hashed)[0] is True
    assert security.verify_password("salah", hashed)[0] is False


def test_verify_without_hash_is_always_false():
    assert security.verify_password("apa saja", None) == (False, None)


def test_refresh_token_is_stored_as_hash():
    token = security.generate_refresh_token()
    assert len(token) >= 60
    assert security.hash_token(token) == security.hash_token(token)
    assert security.hash_token(token) != token


@pytest.mark.parametrize("key", ["", "pendek"])
def test_short_secret_key_is_rejected(monkeypatch, key):
    monkeypatch.setattr(settings, "SECRET_KEY", key)
    with pytest.raises(RuntimeError, match="key:generate"):
        security.check_secret_key()
    with pytest.raises(RuntimeError):
        security.create_access_token(1)
