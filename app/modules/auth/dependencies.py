"""Dependency untuk melindungi endpoint.

from app.modules.auth.dependencies import AdminUser, CurrentUser, require_role

@router.get("/profile")
async def profile(user: CurrentUser): ...          # wajib login

@router.delete("/{id}")
async def destroy(id: int, admin: AdminUser): ...   # wajib admin

router = APIRouter(dependencies=[Depends(require_admin)])  # seluruh router khusus admin
"""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends

from app.core.database import DBSession
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import BearerToken, decode_access_token
from app.modules.user.models import Role, User
from app.modules.user.repository import UserRepository


async def get_current_user(token: BearerToken, db: DBSession) -> User:
    payload = decode_access_token(token)
    try:
        user_id = int(payload["sub"])
    except (TypeError, ValueError):
        raise UnauthorizedError("Token tidak valid") from None

    user = await UserRepository(db).find(user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError("Token tidak valid")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]

# Untuk dipasang di router: APIRouter(dependencies=[Depends(require_login)])
require_login = get_current_user


def require_role(*roles: Role) -> Callable[[User], Awaitable[User]]:
    async def checker(user: CurrentUser) -> User:
        if user.role not in roles:
            raise ForbiddenError()
        return user

    return checker


require_admin = require_role(Role.ADMIN)

AdminUser = Annotated[User, Depends(require_admin)]
