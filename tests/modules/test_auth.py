from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import settings

from .helpers import PASSWORD, auth_header, create_user, login

REGISTER = {"name": "Budi", "email": "Budi@Example.com", "password": PASSWORD}


# ------------------------------------------------------------------ register


def test_register(client):
    response = client.post("/api/auth/register", json=REGISTER)

    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "budi@example.com"  # dinormalisasi ke huruf kecil
    assert body["role"] == "user"
    assert "password" not in body and "password_hash" not in body


def test_register_sends_welcome_email(client, mail_fake):
    client.post("/api/auth/register", json=REGISTER)

    [message] = mail_fake.assert_sent(to="budi@example.com", subject="Selamat datang")
    assert "Budi" in message.html


def test_register_dispatches_welcome_email_job(client):
    from app.core.queue import queue
    from app.modules.user.tasks import send_welcome_email

    fake = queue.fake()
    user_id = client.post("/api/auth/register", json=REGISTER).json()["id"]

    [job] = fake.assert_dispatched(send_welcome_email)
    assert job.args == [user_id]


def test_register_cannot_choose_role(client):
    response = client.post("/api/auth/register", json={**REGISTER, "role": "admin"})
    assert response.json()["role"] == "user"


def test_register_duplicate_email_is_case_insensitive(client):
    client.post("/api/auth/register", json=REGISTER)

    response = client.post("/api/auth/register", json={**REGISTER, "email": "BUDI@example.com"})

    assert response.status_code == 409
    assert response.json() == {"detail": "Email sudah terdaftar"}


def test_register_validation(client):
    response = client.post(
        "/api/auth/register", json={"name": " ", "email": "salah", "password": "pendek"}
    )
    messages = {e["loc"][-1]: e["msg"] for e in response.json()["detail"]}
    assert messages == {
        "name": "Minimal 1 karakter",
        "email": "Alamat email tidak valid",
        "password": "Minimal 8 karakter",
    }


# --------------------------------------------------------------------- login


def test_login_and_me(client):
    client.post("/api/auth/register", json=REGISTER)

    tokens = login(client, "budi@EXAMPLE.com")
    assert tokens["token_type"] == "bearer"
    assert tokens["expires_in"] == settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60

    me = client.get("/api/auth/me", headers=auth_header(tokens))
    assert me.status_code == 200
    assert me.json()["email"] == "budi@example.com"


def test_login_wrong_password_and_unknown_email_look_the_same(client):
    client.post("/api/auth/register", json=REGISTER)

    wrong_password = client.post(
        "/api/auth/login", json={"email": "budi@example.com", "password": "salah12345"}
    )
    unknown_email = client.post(
        "/api/auth/login", json={"email": "siapa@example.com", "password": PASSWORD}
    )

    for response in (wrong_password, unknown_email):
        assert response.status_code == 401
        assert response.json() == {"detail": "Email atau password salah"}
        assert response.headers["WWW-Authenticate"] == "Bearer"


def test_login_is_rate_limited(client):
    payload = {"email": "budi@example.com", "password": "tebak12345"}
    statuses = [client.post("/api/auth/login", json=payload).status_code for _ in range(6)]

    assert statuses == [401] * 5 + [429]
    response = client.post("/api/auth/login", json=payload)
    assert response.json()["detail"].startswith("Terlalu banyak percobaan")
    assert int(response.headers["Retry-After"]) > 0


def test_inactive_user_cannot_login(client, session_factory):
    create_user(session_factory, "nonaktif@example.com", is_active=False)

    response = client.post(
        "/api/auth/login", json={"email": "nonaktif@example.com", "password": PASSWORD}
    )

    assert response.status_code == 403
    assert response.json() == {"detail": "Akun tidak aktif"}


# ------------------------------------------------------------ access token


def test_me_requires_token(client):
    response = client.get("/api/auth/me")
    assert response.status_code == 401
    assert response.json() == {"detail": "Silakan login terlebih dahulu"}


def test_invalid_token(client):
    response = client.get("/api/auth/me", headers={"Authorization": "Bearer ngawur"})
    assert response.status_code == 401
    assert response.json() == {"detail": "Token tidak valid"}


def test_expired_token(client, session_factory):
    user_id = create_user(session_factory, "lama@example.com")
    past = datetime.now(UTC) - timedelta(minutes=1)
    token = jwt.encode(
        {"sub": str(user_id), "type": "access", "exp": past},
        settings.SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401
    assert response.json() == {"detail": "Sesi telah berakhir, silakan login kembali"}


def test_token_signed_with_other_key_is_rejected(client, session_factory):
    user_id = create_user(session_factory, "palsu@example.com")
    forged = jwt.encode(
        {"sub": str(user_id), "type": "access", "exp": datetime.now(UTC) + timedelta(hours=1)},
        "kunci-lain-milik-penyerang-yang-juga-panjang-sekali",
        algorithm="HS256",
    )
    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {forged}"})
    assert response.status_code == 401


def test_deactivated_user_token_stops_working(client, session_factory):
    create_user(session_factory, "admin@example.com", role="admin")
    create_user(session_factory, "budi@example.com")
    user_tokens = login(client, "budi@example.com")
    admin_tokens = login(client, "admin@example.com")
    user_id = client.get("/api/auth/me", headers=auth_header(user_tokens)).json()["id"]

    client.patch(
        f"/api/users/{user_id}", json={"is_active": False}, headers=auth_header(admin_tokens)
    )

    assert client.get("/api/auth/me", headers=auth_header(user_tokens)).status_code == 401


# ----------------------------------------------------------- refresh token


def test_refresh_rotates_tokens(client):
    client.post("/api/auth/register", json=REGISTER)
    first = login(client, "budi@example.com")

    response = client.post("/api/auth/refresh", json={"refresh_token": first["refresh_token"]})

    assert response.status_code == 200
    second = response.json()
    assert second["refresh_token"] != first["refresh_token"]
    assert client.get("/api/auth/me", headers=auth_header(second)).status_code == 200


def test_reused_refresh_token_revokes_all_sessions(client):
    client.post("/api/auth/register", json=REGISTER)
    first = login(client, "budi@example.com")
    second = client.post("/api/auth/refresh", json={"refresh_token": first["refresh_token"]}).json()

    # Token pertama dipakai lagi (misalnya oleh pencuri)
    reused = client.post("/api/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert reused.status_code == 401
    assert reused.json() == {"detail": "Refresh token tidak valid"}

    # Token terbaru milik pemilik asli ikut dicabut
    response = client.post("/api/auth/refresh", json={"refresh_token": second["refresh_token"]})
    assert response.status_code == 401


def test_unknown_refresh_token(client):
    response = client.post("/api/auth/refresh", json={"refresh_token": "tidak-ada"})
    assert response.status_code == 401


def test_logout_revokes_refresh_token(client):
    client.post("/api/auth/register", json=REGISTER)
    tokens = login(client, "budi@example.com")

    assert (
        client.post("/api/auth/logout", json={"refresh_token": tokens["refresh_token"]})
    ).status_code == 204
    response = client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert response.status_code == 401

    # Logout dua kali tetap aman
    assert (
        client.post("/api/auth/logout", json={"refresh_token": tokens["refresh_token"]})
    ).status_code == 204
