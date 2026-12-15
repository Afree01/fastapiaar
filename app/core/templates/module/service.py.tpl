from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ${core}.database import DBSession

from .models import ${class_name}
from .repository import ${class_name}Repository
from .schemas import ${class_name}Create


class ${class_name}Service:
    """Logika bisnis ${class_name}. Transaksi (commit) diatur di sini."""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = ${class_name}Repository(db)

    async def list(self) -> list[${class_name}]:
        return await self.repo.all()

    async def get(self, id: int) -> ${class_name} | None:
        return await self.repo.find(id)

    async def create(self, data: ${class_name}Create) -> ${class_name}:
        obj = await self.repo.create(data.model_dump())
        await self.db.commit()
        return obj


def get_${module}_service(db: DBSession) -> ${class_name}Service:
    return ${class_name}Service(db)


${class_name}ServiceDep = Annotated[${class_name}Service, Depends(get_${module}_service)]
