from sqlalchemy import select

from app.core.repository import BaseRepository

from .models import User


class UserRepository(BaseRepository[User]):
    model = User
    label = "User"

    async def find_by_email(self, email: str) -> User | None:
        return await self.db.scalar(select(User).where(User.email == email.lower()))
