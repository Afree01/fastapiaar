import asyncio
import re
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select

from app.core.config import Settings, settings
from app.core.database import SessionLocal
from app.modules.auth.models import PasswordResetToken
from app.modules.auth.repository import PasswordResetTokenRepository

from .helpers import PASSWORD, create_user, login

EMAIL = "budi@example.com"
NEW_PASSWORD = "passwordbaru123"
GENERIC = "Jika email terdaftar, tautan reset password telah dikirim ke email tersebut."
INVALID = "Tautan reset password tidak valid atau sudah kedaluwarsa"


def forgot(client, email=EMAIL):
    return client.post("/api/auth/forgot-password", json={"email": email})


def reset(client, token, password=NEW_PASSWORD):
    return client.post("/api/auth/reset-password", json={"token": token, "password": password})


def token_from(message) -> str:
    match = re.search(r"token=([A-Za-z0-9_-]+)", message.text)
    assert match, message.text
    return match.group(1)


def db_run(fn):
    async def run():
        async with SessionLocal() as db:
            result = await fn(db)
            await db.commit()
            return result

    return asyncio.run(run())


def count_reset_tokens() -> int:
    return db_run(lambda db: db.scalar(select(func.count()).select_from(PasswordResetToken)))


@pytest.fixture
def user(session_factory):
    return create_user(session_factory, EMAIL)


# --- Minta tautan reset ------------------------------------------------------------


def test_forgot_password_sends_email_with_link(client, user, mail_fake):
    response = forgot(client)

    assert response.status_code == 202
    assert response.json() == {"message": GENERIC}
    [message] = mail_fake.assert_sent(to=EMAIL, subject="Reset password")
    assert f"{settings.APP_URL}/reset-password?token=" in message.text
    assert f"{settings.APP_URL}/reset-password?token=" in message.html


def test_token_is_stored_hashed(client, user, mail_fake):
    forgot(client)
    token = token_from(mail_fake.sent[0])

    stored = db_run(lambda db: db.scalar(select(PasswordResetToken.token_hash)))
    assert stored != token and len(stored) == 64


@pytest.mark.parametrize(
    ("email", "extra"),
    [("tidak-ada@example.com", None), (EMAIL, {"is_active": False})],
    ids=["tidak-terdaftar", "tidak-aktif"],
)
def test_forgot_password_same_answer_without_email(
    client, session_factory, mail_fake, email, extra
):
    if extra:
        create_user(session_factory, EMAIL, **extra)

    response = forgot(client, email)

    assert response.status_code == 202
    assert response.json() == {"message": GENERIC}
    mail_fake.assert_nothing_sent()
    assert count_reset_tokens() == 0


def test_forgot_password_validates_email(client):
    response = forgot(client, "bukan-email")
    assert response.status_code == 422


def test_forgot_password_email_is_case_insensitive(client, user, mail_fake):
    forgot(client, "BUDI@Example.com")
    mail_fake.assert_sent(to=EMAIL)


def test_repeated_requests_are_throttled_per_account(client, user, mail_fake):
    forgot(client)
    response = forgot(client)

    assert response.status_code == 202
    assert response.json() == {"message": GENERIC}
    mail_fake.assert_sent(to=EMAIL, count=1)


def test_new_link_invalidates_previous_one(client, user, mail_fake, monkeypatch):
    monkeypatch.setattr(settings, "PASSWORD_RESET_THROTTLE_SECONDS", 0)
    forgot(client)
    forgot(client)
    first, second = (token_from(m) for m in mail_fake.assert_sent(to=EMAIL, count=2))

    assert reset(client, first).status_code == 400
    assert reset(client, second).status_code == 200
    assert count_reset_tokens() == 0


def test_forgot_password_is_rate_limited(client):
    for _ in range(5):
        assert forgot(client, "x@example.com").status_code == 202
    assert forgot(client, "x@example.com").status_code == 429


# --- Reset password ------------------------------------------------------------------


@pytest.fixture
def token(client, user, mail_fake):
    forgot(client)
    return token_from(mail_fake.sent[0])


def test_reset_password_changes_password(client, token, mail_fake):
    response = reset(client, token)
    mail_fake.assert_sent(to=EMAIL, subject="Anda telah diubah")

    assert response.status_code == 200
    assert "Password berhasil diubah" in response.json()["message"]
    login(client, EMAIL, NEW_PASSWORD)
    old = client.post("/api/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert old.status_code == 401


def test_reset_password_revokes_existing_sessions(client, user, mail_fake):
    tokens = login(client, EMAIL)
    forgot(client)

    assert reset(client, token_from(mail_fake.sent[0])).status_code == 200

    response = client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert response.status_code == 401


def test_token_can_only_be_used_once(client, token):
    assert reset(client, token).status_code == 200

    response = reset(client, token, "passwordlain123")
    assert response.status_code == 400
    assert response.json() == {"detail": INVALID}
    login(client, EMAIL, NEW_PASSWORD)


def test_expired_token_is_rejected(client, token):
    expired = datetime.now(UTC) - timedelta(seconds=1)

    async def expire(db):
        (await db.scalars(select(PasswordResetToken))).one().expires_at = expired

    db_run(expire)

    response = reset(client, token)
    assert response.status_code == 400
    assert response.json() == {"detail": INVALID}


def test_unknown_token_is_rejected(client, user):
    response = reset(client, "token-ngawur")
    assert response.status_code == 400
    assert response.json() == {"detail": INVALID}


def test_deactivated_user_cannot_reset(client, token, user):
    async def deactivate(db):
        from app.modules.user.models import User

        (await db.get(User, user)).is_active = False

    db_run(deactivate)
    assert reset(client, token).status_code == 400


def test_weak_password_is_rejected_and_token_stays_valid(client, token):
    response = reset(client, token, "pendek")
    assert response.status_code == 422
    assert reset(client, token).status_code == 200


# --- Konfigurasi -------------------------------------------------------------------------


def test_custom_reset_url(client, user, mail_fake, monkeypatch):
    monkeypatch.setattr(
        settings, "PASSWORD_RESET_URL", "https://app.example.com/atur-password/{token}"
    )
    forgot(client)

    message = mail_fake.sent[0]
    assert re.search(r"https://app\.example\.com/atur-password/[A-Za-z0-9_-]{40,}", message.text)


def test_reset_url_setting_must_contain_token_placeholder():
    with pytest.raises(ValidationError, match=r"\{token\}"):
        Settings(PASSWORD_RESET_URL="https://app.example.com/reset")


# --- Halaman bawaan dan pembersihan ------------------------------------------------------


def test_reset_page(client):
    response = client.get("/reset-password?token=abc", headers={"accept": "text/html"})

    assert response.status_code == 200
    assert "Buat password baru" in response.text
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "/api/auth/reset-password" in response.text


def test_delete_expired_reset_tokens(client, user, mail_fake, monkeypatch):
    monkeypatch.setattr(settings, "PASSWORD_RESET_EXPIRE_MINUTES", -1)
    forgot(client)
    assert count_reset_tokens() == 1

    deleted = db_run(lambda db: PasswordResetTokenRepository(db).delete_expired())

    assert deleted == 1
    assert count_reset_tokens() == 0


def test_old_device_refreshing_does_not_log_out_after_reset(client, user, mail_fake):
    laptop = login(client, EMAIL)
    forgot(client)
    assert reset(client, token_from(mail_fake.sent[0])).status_code == 200
    phone = login(client, EMAIL, NEW_PASSWORD)

    stale = client.post("/api/auth/refresh", json={"refresh_token": laptop["refresh_token"]})
    assert stale.status_code == 401

    response = client.post("/api/auth/refresh", json={"refresh_token": phone["refresh_token"]})
    assert response.status_code == 200
