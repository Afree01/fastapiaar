from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import ${class_name}


class ${class_name}Repository:
    """Akses database untuk ${class_name}. Hanya query, tanpa logika bisnis."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def all(self) -> list[${class_name}]:
        result = await self.db.scalars(select(${class_name}).order_by(${class_name}.id))
        return list(result)

    async def find(self, id: int) -> ${class_name} | None:
        return await self.db.get(${class_name}, id)

    async def create(self, data: dict) -> ${class_name}:
        obj = ${class_name}(**data)
        self.db.add(obj)
        await self.db.flush()
        await self.db.refresh(obj)
        return obj
