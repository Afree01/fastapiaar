import asyncio

from app.modules.user.models import Role
from app.modules.user.schemas import UserCreate
from app.modules.user.service import UserService

PASSWORD = "rahasia123"


def create_user(session_factory, email: str, role: Role = Role.USER, **extra) -> int:
    async def run() -> int:
        async with session_factory() as db:
            data = UserCreate(name="Tester", email=email, password=PASSWORD, role=role)
            user = await UserService(db).create(data)
            for key, value in extra.items():
                setattr(user, key, value)
            await db.commit()
            return user.id

    return asyncio.run(run())


def login(client, email: str, password: str = PASSWORD) -> dict:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()


def auth_header(tokens: dict) -> dict:
    return {"Authorization": f"Bearer {tokens['access_token']}"}
