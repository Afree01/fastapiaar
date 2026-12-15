import asyncio

from sqlalchemy import func, select

from app.modules.auth.models import RefreshToken

from .helpers import PASSWORD, auth_header, create_user, login


def _admin(client, session_factory) -> dict:
    create_user(session_factory, "admin@example.com", role="admin")
    return auth_header(login(client, "admin@example.com"))


def test_regular_user_is_forbidden(client, session_factory):
    create_user(session_factory, "budi@example.com")
    headers = auth_header(login(client, "budi@example.com"))

    response = client.get("/api/users", headers=headers)

    assert response.status_code == 403
    assert response.json() == {"detail": "Anda tidak memiliki akses"}


def test_guest_is_unauthorized(client):
    assert client.get("/api/users").status_code == 401


def test_admin_crud(client, session_factory):
    headers = _admin(client, session_factory)

    created = client.post(
        "/api/users",
        json={"name": "Siti", "email": "siti@example.com", "password": PASSWORD, "role": "admin"},
        headers=headers,
    )
    assert created.status_code == 201
    user_id = created.json()["id"]
    assert created.json()["role"] == "admin"

    listing = client.get("/api/users", headers=headers).json()
    assert listing["meta"]["total"] == 2

    updated = client.patch(
        f"/api/users/{user_id}", json={"name": "Siti A.", "password": "baru12345"}, headers=headers
    )
    assert updated.json()["name"] == "Siti A."
    login(client, "siti@example.com", "baru12345")  # password baru berlaku

    assert client.delete(f"/api/users/{user_id}", headers=headers).status_code == 204
    assert client.get(f"/api/users/{user_id}", headers=headers).status_code == 404


def test_admin_cannot_lock_themselves_out(client, session_factory):
    headers = _admin(client, session_factory)
    my_id = client.get("/api/auth/me", headers=headers).json()["id"]

    for payload in ({"role": "user"}, {"is_active": False}):
        response = client.patch(f"/api/users/{my_id}", json=payload, headers=headers)
        assert response.status_code == 400

    response = client.delete(f"/api/users/{my_id}", headers=headers)
    assert response.status_code == 400
    assert response.json() == {"detail": "Tidak bisa menghapus akun sendiri"}

    # Mengubah nama sendiri tetap boleh
    assert client.patch(f"/api/users/{my_id}", json={"name": "Bos"}, headers=headers).is_success


def test_deleting_user_also_deletes_their_sessions(client, session_factory):
    headers = _admin(client, session_factory)
    user_id = create_user(session_factory, "budi@example.com")
    login(client, "budi@example.com")

    client.delete(f"/api/users/{user_id}", headers=headers)

    async def count_tokens() -> int:
        async with session_factory() as db:
            stmt = select(func.count()).where(RefreshToken.user_id == user_id)
            return await db.scalar(stmt)

    assert asyncio.run(count_tokens()) == 0
