from typing import Annotated, Any

from fastapi import Depends

from app.core.database import DBSession
from app.core.exceptions import ConflictError
from app.core.security import hash_password
from app.core.service import BaseService

from .models import User
from .repository import UserRepository
from .schemas import UserCreate, UserUpdate


class UserService(BaseService[User]):
    repository_class = UserRepository
    repo: UserRepository

    async def create(self, data: UserCreate) -> User:
        email = data.email.lower()
        if await self.repo.find_by_email(email):
            raise ConflictError("Email sudah terdaftar")

        values = data.model_dump(exclude={"password"})
        values.update(email=email, password_hash=hash_password(data.password))
        user = await self.repo.create(values)
        await self.db.commit()
        return user

    async def update(self, id: Any, data: UserUpdate) -> User:
        values = data.model_dump(exclude_unset=True, exclude_none=True)
        if "password" in values:
            values["password_hash"] = hash_password(values.pop("password"))

        user = await self.get(id)
        user = await self.repo.update(user, values)
        await self.db.commit()
        return user


def get_user_service(db: DBSession) -> UserService:
    return UserService(db)


UserServiceDep = Annotated[UserService, Depends(get_user_service)]
