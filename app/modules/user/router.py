"""Manajemen user. Semua endpoint di sini khusus admin."""

from fastapi import APIRouter, Depends, status

from app.core.exceptions import BadRequestError
from app.core.pagination import Page, PageParamsDep
from app.modules.auth.dependencies import AdminUser, require_admin

from .schemas import UserCreate, UserRead, UserUpdate
from .service import UserServiceDep

router = APIRouter(prefix="/users", tags=["Users"], dependencies=[Depends(require_admin)])


@router.get("", response_model=Page[UserRead])
async def index(service: UserServiceDep, params: PageParamsDep):
    return await service.paginate(params)


@router.get("/{id}", response_model=UserRead)
async def show(id: int, service: UserServiceDep):
    return await service.get(id)


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def store(data: UserCreate, service: UserServiceDep):
    return await service.create(data)


@router.patch("/{id}", response_model=UserRead)
async def update(id: int, data: UserUpdate, service: UserServiceDep, admin: AdminUser):
    if id == admin.id and (data.role not in (None, admin.role) or data.is_active is False):
        raise BadRequestError("Tidak bisa mengubah role atau menonaktifkan akun sendiri")
    return await service.update(id, data)


@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def destroy(id: int, service: UserServiceDep, admin: AdminUser) -> None:
    if id == admin.id:
        raise BadRequestError("Tidak bisa menghapus akun sendiri")
    await service.delete(id)
