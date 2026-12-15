from functools import cache
from typing import Any

from app.core.factory import Factory
from app.core.security import hash_password

from .models import Role, User

DEFAULT_PASSWORD = "password123"


@cache
def _hashed(password: str) -> str:
    # Hash Argon2 sengaja lambat; cukup dihitung sekali per password.
    return hash_password(password)


class UserFactory(Factory[User]):
    """UserFactory().create(), UserFactory().admin().create(password="rahasia123")"""

    model = User

    def definition(self, n: int) -> dict[str, Any]:
        return {
            "name": f"User {n}",
            "email": f"user{n}@example.com",
            "password_hash": _hashed(DEFAULT_PASSWORD),
            "role": Role.USER,
            "is_active": True,
        }

    def attributes(self, **overrides: Any) -> dict[str, Any]:
        password = overrides.pop("password", None)
        attributes = super().attributes(**overrides)
        if password is not None:
            attributes["password_hash"] = _hashed(password)
        return attributes

    def admin(self) -> "UserFactory":
        return self.state(role=Role.ADMIN)

    def inactive(self) -> "UserFactory":
        return self.state(is_active=False)
