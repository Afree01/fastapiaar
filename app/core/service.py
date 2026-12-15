from typing import Any, ClassVar

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from .database import Base
from .pagination import PageParams, Paginated
from .repository import BaseRepository


class BaseService[ModelT: Base]:
    """Logika bisnis generik dengan CRUD lengkap. Setiap operasi tulis di-commit di sini.

    Contoh:
        class ProductService(BaseService[Product]):
            repository_class = ProductRepository

    Override method mana pun untuk menambah aturan bisnis, misalnya validasi
    sebelum `create`, lalu panggil `super().create(data)`.
    """

    repository_class: ClassVar[type[BaseRepository[Any]]]

    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo: BaseRepository[ModelT] = self.repository_class(db)

    async def list(self) -> list[ModelT]:
        return await self.repo.all()

    async def paginate(self, params: PageParams) -> Paginated[ModelT]:
        return await self.repo.paginate(params)

    async def get(self, id: Any) -> ModelT:
        """Ambil satu data; melempar NotFoundError (404) jika tidak ada."""
        return await self.repo.find_or_fail(id)

    async def create(self, data: BaseModel) -> ModelT:
        obj = await self.repo.create(data.model_dump())
        await self.db.commit()
        return obj

    async def update(self, id: Any, data: BaseModel) -> ModelT:
        """Partial update: hanya field yang dikirim client yang diubah."""
        obj = await self.get(id)
        obj = await self.repo.update(obj, data.model_dump(exclude_unset=True))
        await self.db.commit()
        return obj

    async def delete(self, id: Any) -> None:
        obj = await self.get(id)
        await self.repo.delete(obj)
        await self.db.commit()
