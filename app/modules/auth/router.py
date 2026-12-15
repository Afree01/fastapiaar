from fastapi import APIRouter, Depends, status

from app.core.config import settings
from app.core.rate_limit import rate_limit
from app.modules.user.schemas import UserRead

from .dependencies import CurrentUser
from .schemas import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
)
from .service import AuthServiceDep

router = APIRouter(prefix="/auth", tags=["Auth"])

# Mencegah tebak-tebakan password dan pendaftaran massal (per IP, per endpoint).
throttle = [Depends(rate_limit(settings.AUTH_RATE_LIMIT))]


@router.post(
    "/register",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=throttle,
)
async def register(data: RegisterRequest, service: AuthServiceDep):
    return await service.register(data)


@router.post("/login", response_model=TokenResponse, dependencies=throttle)
async def login(data: LoginRequest, service: AuthServiceDep):
    return await service.login(data)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(data: RefreshRequest, service: AuthServiceDep):
    return await service.refresh(data.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(data: RefreshRequest, service: AuthServiceDep) -> None:
    await service.logout(data.refresh_token)


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=throttle,
)
async def forgot_password(data: ForgotPasswordRequest, service: AuthServiceDep):
    await service.forgot_password(data.email)
    # Jawaban sama untuk email terdaftar maupun tidak.
    return {
        "message": "Jika email terdaftar, tautan reset password telah dikirim ke email tersebut."
    }


@router.post("/reset-password", response_model=MessageResponse, dependencies=throttle)
async def reset_password(data: ResetPasswordRequest, service: AuthServiceDep):
    await service.reset_password(data)
    return {"message": "Password berhasil diubah. Silakan login dengan password baru."}


@router.post("/change-password", response_model=TokenResponse, dependencies=throttle)
async def change_password(data: ChangePasswordRequest, user: CurrentUser, service: AuthServiceDep):
    return await service.change_password(user, data)


@router.get("/me", response_model=UserRead)
async def me(user: CurrentUser):
    return user
