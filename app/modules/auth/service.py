from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import DBSession
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_token,
    refresh_token_expiry,
    verify_password,
)
from app.modules.user.models import User
from app.modules.user.schemas import UserCreate
from app.modules.user.service import UserService
from app.modules.user.tasks import send_welcome_email

from .models import RefreshToken
from .repository import RefreshTokenRepository
from .schemas import LoginRequest, RegisterRequest, TokenResponse

INVALID_REFRESH_TOKEN = "Refresh token tidak valid"


class AuthService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.users = UserService(db)
        self.tokens = RefreshTokenRepository(db)

    async def register(self, data: RegisterRequest) -> User:
        # Registrasi publik selalu menjadi role "user"; admin dibuat lewat CLI atau admin lain.
        user = await self.users.create(UserCreate(**data.model_dump()))
        # Dispatch setelah commit (di dalam users.create), jadi worker pasti melihat user-nya.
        await send_welcome_email.dispatch(user.id)
        return user

    async def login(self, data: LoginRequest) -> TokenResponse:
        user = await self.users.repo.find_by_email(data.email)
        valid, new_hash = verify_password(data.password, user.password_hash if user else None)
        if user is None or not valid:
            raise UnauthorizedError("Email atau password salah")
        if not user.is_active:
            raise ForbiddenError("Akun tidak aktif")

        if new_hash:  # parameter hashing sudah diperbarui -> simpan hash versi baru
            user.password_hash = new_hash
        return await self._issue_tokens(user)

    async def refresh(self, raw_token: str) -> TokenResponse:
        """Tukar refresh token dengan pasangan token baru. Token lama langsung dicabut."""
        token = await self.tokens.find_by_hash(hash_token(raw_token))
        if token is None:
            raise UnauthorizedError(INVALID_REFRESH_TOKEN)

        if token.revoked_at is not None:
            # Token yang sudah dipakai, dipakai lagi: kemungkinan dicuri.
            # Cabut semua sesi user ini supaya pencuri maupun pemilik harus login ulang.
            await self.tokens.revoke_all_for_user(token.user_id)
            await self.db.commit()
            raise UnauthorizedError(INVALID_REFRESH_TOKEN)

        if token.expires_at <= datetime.now(UTC):
            raise UnauthorizedError("Sesi telah berakhir, silakan login kembali")

        user = await self.users.repo.find(token.user_id)
        if user is None or not user.is_active:
            raise UnauthorizedError(INVALID_REFRESH_TOKEN)

        token.revoked_at = datetime.now(UTC)
        return await self._issue_tokens(user)

    async def logout(self, raw_token: str) -> None:
        token = await self.tokens.find_by_hash(hash_token(raw_token))
        if token is not None and token.revoked_at is None:
            token.revoked_at = datetime.now(UTC)
            await self.db.commit()

    async def _issue_tokens(self, user: User) -> TokenResponse:
        access_token, expires_in = create_access_token(user.id)
        refresh_token = generate_refresh_token()
        self.db.add(
            RefreshToken(
                user_id=user.id,
                token_hash=hash_token(refresh_token),
                expires_at=refresh_token_expiry(),
            )
        )
        await self.db.commit()
        return TokenResponse(
            access_token=access_token, refresh_token=refresh_token, expires_in=expires_in
        )


def get_auth_service(db: DBSession) -> AuthService:
    return AuthService(db)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
