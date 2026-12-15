"""Alat bantu test dari framework: plugin, fixture, acting_as, Factory."""

import asyncio

import pytest

from app.core.config import settings
from app.core.testing import acting_as
from app.modules.user.factories import DEFAULT_PASSWORD, UserFactory
from app.modules.user.models import Role, User
from app.modules.user.tasks import send_welcome_email


def test_environment_is_forced_to_safe_values():
    assert settings.APP_ENV == "testing"
    assert settings.DATABASE_URL == "sqlite+aiosqlite:///:memory:"
    assert settings.QUEUE_DRIVER == "sync"


# ------------------------------------------------------------------ Factory


def test_factory_sequence_and_overrides(session_factory):
    first, second = UserFactory().create_many(2)
    custom = UserFactory().create(name="Siti", email="siti@example.com")

    assert first.id and second.id and first.email != second.email
    assert (custom.name, custom.email) == ("Siti", "siti@example.com")


def test_factory_states(session_factory):
    admin = UserFactory().admin().inactive().create()
    assert (admin.role, admin.is_active) == (Role.ADMIN, False)


def test_make_does_not_save(session_factory):
    user = UserFactory().make()
    assert isinstance(user, User)
    assert user.id is None


def test_create_inside_async_code_gives_clear_error(session_factory):
    async def inside_async():
        UserFactory().create()

    with pytest.raises(RuntimeError, match="acreate"):
        asyncio.run(inside_async())

    async def correct():
        return await UserFactory().acreate()

    assert asyncio.run(correct()).id


def test_user_factory_password(client):
    UserFactory().create(email="a@example.com")
    UserFactory().create(email="b@example.com", password="lainlagi123")

    ok_default = client.post(
        "/api/auth/login", json={"email": "a@example.com", "password": DEFAULT_PASSWORD}
    )
    ok_custom = client.post(
        "/api/auth/login", json={"email": "b@example.com", "password": "lainlagi123"}
    )
    assert ok_default.status_code == ok_custom.status_code == 200


# ---------------------------------------------------------------- acting_as


def test_acting_as(client):
    admin = UserFactory().admin().create()

    acting_as(client, admin)

    assert client.get("/api/auth/me").json()["id"] == admin.id
    assert client.get("/api/users").status_code == 200


def test_acting_as_regular_user_is_forbidden_on_admin_routes(client):
    acting_as(client, UserFactory().create())
    assert client.get("/api/users").status_code == 403


# ------------------------------------------------------------ Fake fixtures


def test_queue_fake_fixture(client, queue_fake, mail_fake):
    client.post(
        "/api/auth/register",
        json={"name": "Budi", "email": "budi@example.com", "password": "rahasia123"},
    )

    queue_fake.assert_dispatched(send_welcome_email)
    mail_fake.assert_nothing_sent()  # job dicatat, belum dijalankan

    asyncio.run(queue_fake.run_all())
    mail_fake.assert_sent(to="budi@example.com")
