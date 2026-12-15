from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import DBSession
from app.core.exceptions import BadRequestError, ForbiddenError, UnauthorizedError
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    generate_token,
    hash_password,
    hash_token,
    refresh_token_expiry,
    verify_password,
)
from app.modules.user.models import User
from app.modules.user.schemas import UserCreate
from app.modules.user.service import UserService
from app.modules.user.tasks import send_welcome_email

from .models import PasswordResetToken, RefreshToken
from .repository import PasswordResetTokenRepository, RefreshTokenRepository
from .schemas import (
    ChangePasswordRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
)
from .tasks import send_password_changed_email, send_password_reset_email

INVALID_REFRESH_TOKEN = "Refresh token tidak valid"
INVALID_RESET_TOKEN = "Tautan reset password tidak valid atau sudah kedaluwarsa"


class AuthService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.users = UserService(db)
        self.tokens = RefreshTokenRepository(db)
        self.resets = PasswordResetTokenRepository(db)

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

    async def forgot_password(self, email: str) -> None:
        """Kirim email reset password jika akunnya ada dan aktif.

        Tidak pernah memberi tahu apakah email terdaftar: pemanggil selalu mendapat jawaban
        yang sama, supaya endpoint ini tidak bisa dipakai untuk menebak email pengguna.
        """
        user = await self.users.repo.find_by_email(email)
        if user is None or not user.is_active:
            return

        now = datetime.now(UTC)
        latest = await self.resets.latest_for_user(user.id)
        throttle = timedelta(seconds=settings.PASSWORD_RESET_THROTTLE_SECONDS)
        if latest is not None and latest.created_at > now - throttle:
            return  # email reset baru saja dikirim; cegah banjir email ke korban

        # Hanya tautan terbaru yang berlaku.
        await self.resets.delete_for_user(user.id)
        raw_token = generate_token()
        self.db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_token(raw_token),
                expires_at=now + timedelta(minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES),
            )
        )
        await self.db.commit()
        await send_password_reset_email.dispatch(user.id, raw_token)

    async def reset_password(self, data: ResetPasswordRequest) -> None:
        token = await self.resets.find_by_hash(hash_token(data.token))
        if token is None or token.expires_at <= datetime.now(UTC):
            raise BadRequestError(INVALID_RESET_TOKEN)

        user = await self.users.repo.find(token.user_id)
        if user is None or not user.is_active:
            raise BadRequestError(INVALID_RESET_TOKEN)

        user.password_hash = hash_password(data.password)
        # Token sekali pakai, dan semua sesi lama dicabut: siapa pun yang mungkin memegang
        # sesi atau tautan lama harus login ulang dengan password baru.
        await self.resets.delete_for_user(user.id)
        await self.tokens.delete_all_for_user(user.id)
        await self.db.commit()
        await send_password_changed_email.dispatch(user.id, _now_label())

    async def change_password(self, user: User, data: ChangePasswordRequest) -> TokenResponse:
        """Ganti password user yang sedang login.

        Perangkat lain dikeluarkan (refresh token dicabut); perangkat ini mendapat pasangan
        token baru supaya tetap login.
        """
        valid, _ = verify_password(data.current_password, user.password_hash)
        if not valid:
            # 400, bukan 401: token login-nya sah, hanya password lamanya yang salah.
            raise BadRequestError("Password saat ini salah")
        same, _ = verify_password(data.password, user.password_hash)
        if same:
            raise BadRequestError("Password baru harus berbeda dari password saat ini")

        user.password_hash = hash_password(data.password)
        await self.resets.delete_for_user(user.id)
        await self.tokens.delete_all_for_user(user.id)
        tokens = await self._issue_tokens(user)  # commit di sini

        await send_password_changed_email.dispatch(user.id, _now_label())
        return tokens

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


def _now_label() -> str:
    return datetime.now(UTC).strftime("%d-%m-%Y %H:%M UTC")


def get_auth_service(db: DBSession) -> AuthService:
    return AuthService(db)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
