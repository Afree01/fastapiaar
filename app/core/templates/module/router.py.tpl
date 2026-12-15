from fastapi import APIRouter, HTTPException, status

from .schemas import ${class_name}Create, ${class_name}Read
from .service import ${class_name}ServiceDep

router = APIRouter(prefix="/${url}", tags=["${title}"])


@router.get("", response_model=list[${class_name}Read])
async def index(service: ${class_name}ServiceDep):
    return await service.list()


@router.get("/{id}", response_model=${class_name}Read)
async def show(id: int, service: ${class_name}ServiceDep):
    obj = await service.get(id)
    if obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "${class_name} tidak ditemukan")
    return obj


@router.post("", response_model=${class_name}Read, status_code=status.HTTP_201_CREATED)
async def store(data: ${class_name}Create, service: ${class_name}ServiceDep):
    return await service.create(data)
