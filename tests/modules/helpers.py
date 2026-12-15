from app.modules.user.factories import DEFAULT_PASSWORD as PASSWORD
from app.modules.user.factories import UserFactory
from app.modules.user.models import Role

__all__ = ["PASSWORD", "auth_header", "create_user", "login"]


def create_user(session_factory, email: str, role: Role = Role.USER, **extra) -> int:
    return UserFactory().create(email=email, role=role, **extra).id


def login(client, email: str, password: str = PASSWORD) -> dict:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()


def auth_header(tokens: dict) -> dict:
    return {"Authorization": f"Bearer {tokens['access_token']}"}
