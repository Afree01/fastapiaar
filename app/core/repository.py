from typing import Any, ClassVar

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .database import Base
from .exceptions import NotFoundError
from .pagination import PageParams, Paginated


class BaseRepository[ModelT: Base]:
    """Akses database generik. Hanya query (flush), commit diatur oleh service.

    Contoh:
        class ProductRepository(BaseRepository[Product]):
            model = Product
    """

    model: ClassVar[type[Any]]
    label: ClassVar[str | None] = None  # Nama di pesan error, default: nama class model

    def __init__(self, db: AsyncSession):
        self.db = db

    def query(self) -> Select[tuple[ModelT]]:
        """Query dasar (urut berdasarkan primary key). Override untuk filter default."""
        return select(self.model).order_by(*self.model.__mapper__.primary_key)

    async def all(self) -> list[ModelT]:
        return list(await self.db.scalars(self.query()))

    async def paginate(
        self, params: PageParams, stmt: Select[tuple[ModelT]] | None = None
    ) -> Paginated[ModelT]:
        stmt = self.query() if stmt is None else stmt
        total = await self.db.scalar(
            select(func.count()).select_from(stmt.order_by(None).subquery())
        )
        items = await self.db.scalars(stmt.offset(params.offset).limit(params.per_page))
        return Paginated.create(list(items), total or 0, params)

    async def find(self, id: Any) -> ModelT | None:
        return await self.db.get(self.model, id)

    async def find_or_fail(self, id: Any) -> ModelT:
        obj = await self.find(id)
        if obj is None:
            raise NotFoundError(f"{self.label or self.model.__name__} tidak ditemukan")
        return obj

    async def create(self, data: dict[str, Any]) -> ModelT:
        obj = self.model(**data)
        self.db.add(obj)
        await self.db.flush()
        await self.db.refresh(obj)
        return obj

    async def update(self, obj: ModelT, data: dict[str, Any]) -> ModelT:
        for key, value in data.items():
            setattr(obj, key, value)
        await self.db.flush()
        await self.db.refresh(obj)
        return obj

    async def delete(self, obj: ModelT) -> None:
        await self.db.delete(obj)
        await self.db.flush()
