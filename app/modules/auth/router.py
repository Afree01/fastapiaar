from fastapi import APIRouter, Depends, status

from app.core.config import settings
from app.core.rate_limit import rate_limit
from app.modules.user.schemas import UserRead

from .dependencies import CurrentUser
from .schemas import LoginRequest, RefreshRequest, RegisterRequest, TokenResponse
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


@router.get("/me", response_model=UserRead)
async def me(user: CurrentUser):
    return user
