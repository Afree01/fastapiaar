from fastapi import APIRouter, status

from ${core}.pagination import Page, PageParamsDep

from .schemas import ${class_name}Create, ${class_name}Read, ${class_name}Update
from .service import ${class_name}ServiceDep

router = APIRouter(prefix="/${url}", tags=["${title}"])


@router.get("", response_model=Page[${class_name}Read])
async def index(service: ${class_name}ServiceDep, params: PageParamsDep):
    return await service.paginate(params)


@router.get("/{id}", response_model=${class_name}Read)
async def show(id: int, service: ${class_name}ServiceDep):
    return await service.get(id)


@router.post("", response_model=${class_name}Read, status_code=status.HTTP_201_CREATED)
async def store(data: ${class_name}Create, service: ${class_name}ServiceDep):
    return await service.create(data)


@router.patch("/{id}", response_model=${class_name}Read)
async def update(id: int, data: ${class_name}Update, service: ${class_name}ServiceDep):
    return await service.update(id, data)


@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def destroy(id: int, service: ${class_name}ServiceDep) -> None:
    await service.delete(id)
