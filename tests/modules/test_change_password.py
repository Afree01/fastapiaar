import pytest

from .helpers import PASSWORD, auth_header, create_user, login

EMAIL = "budi@example.com"
NEW_PASSWORD = "passwordbaru123"
CHANGED_SUBJECT = "Anda telah diubah"


@pytest.fixture
def tokens(client, session_factory):
    create_user(session_factory, EMAIL)
    return login(client, EMAIL)


def change(client, tokens, current=PASSWORD, new=NEW_PASSWORD):
    return client.post(
        "/api/auth/change-password",
        json={"current_password": current, "password": new},
        headers=auth_header(tokens),
    )


def test_change_password(client, tokens):
    response = change(client, tokens)

    assert response.status_code == 200
    login(client, EMAIL, NEW_PASSWORD)
    old = client.post("/api/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert old.status_code == 401


def test_current_device_stays_logged_in_other_sessions_revoked(client, tokens):
    other_device = login(client, EMAIL)

    new_tokens = change(client, tokens).json()

    assert set(new_tokens) >= {"access_token", "refresh_token", "expires_in"}
    assert client.get("/api/auth/me", headers=auth_header(new_tokens)).status_code == 200
    refreshed = client.post(
        "/api/auth/refresh", json={"refresh_token": new_tokens["refresh_token"]}
    )
    assert refreshed.status_code == 200

    for old in (tokens, other_device):
        response = client.post("/api/auth/refresh", json={"refresh_token": old["refresh_token"]})
        assert response.status_code == 401


def test_sends_security_notification(client, tokens, mail_fake):
    change(client, tokens)

    [message] = mail_fake.assert_sent(to=EMAIL, subject=CHANGED_SUBJECT)
    assert "Jika BUKAN Anda" in message.text
    assert "UTC" in message.text


def test_wrong_current_password(client, tokens, mail_fake):
    response = change(client, tokens, current="salah12345")

    assert response.status_code == 400
    assert response.json() == {"detail": "Password saat ini salah"}
    login(client, EMAIL, PASSWORD)  # password tidak berubah
    mail_fake.assert_nothing_sent()


def test_new_password_must_differ(client, tokens):
    response = change(client, tokens, new=PASSWORD)

    assert response.status_code == 400
    assert response.json() == {"detail": "Password baru harus berbeda dari password saat ini"}


def test_new_password_validated(client, tokens):
    response = change(client, tokens, new="pendek")

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "password"]


def test_requires_login(client):
    response = client.post(
        "/api/auth/change-password",
        json={"current_password": PASSWORD, "password": NEW_PASSWORD},
    )
    assert response.status_code == 401


def test_pending_reset_links_are_invalidated(client, tokens, mail_fake):
    client.post("/api/auth/forgot-password", json={"email": EMAIL})
    reset_mail = mail_fake.sent[0]
    token = reset_mail.text.split("token=")[1].split()[0]

    change(client, tokens)

    response = client.post(
        "/api/auth/reset-password", json={"token": token, "password": "passwordlain123"}
    )
    assert response.status_code == 400


def test_guessing_current_password_is_rate_limited(client, tokens):
    for _ in range(5):
        assert change(client, tokens, current="tebakan123").status_code == 400
    assert change(client, tokens, current="tebakan123").status_code == 429


def test_old_device_refreshing_does_not_log_out_new_session(client, tokens):
    """Laptop dengan token lama mencoba refresh setelah password diganti di HP:
    laptop ditolak, tapi HP tidak boleh ikut ter-logout."""
    laptop = login(client, EMAIL)
    phone = change(client, tokens).json()

    stale = client.post("/api/auth/refresh", json={"refresh_token": laptop["refresh_token"]})
    assert stale.status_code == 401

    response = client.post("/api/auth/refresh", json={"refresh_token": phone["refresh_token"]})
    assert response.status_code == 200


def test_reused_rotated_token_still_revokes_all_sessions(client, tokens):
    """Deteksi pencurian untuk token hasil rotasi tetap bekerja."""
    rotated = client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    newest = rotated.json()

    # Token lama yang sudah dirotasi dipakai lagi -> semua sesi dicabut.
    client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]})

    response = client.post("/api/auth/refresh", json={"refresh_token": newest["refresh_token"]})
    assert response.status_code == 401
