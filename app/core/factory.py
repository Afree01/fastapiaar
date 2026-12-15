"""Pembuat data contoh untuk test (dan seeder), mirip model factory di Laravel.

    class ProductFactory(Factory[Product]):
        model = Product

        def definition(self, n: int) -> dict:
            return {"name": f"Produk {n}", "price": 1000 * n}

        def free(self) -> "ProductFactory":          # "state"
            return self.state(price=0)

    ProductFactory().create()                        # simpan 1 (sync, untuk test biasa)
    ProductFactory().free().create_many(3)           # simpan 3 dengan state
    ProductFactory().create(name="Kopi")             # timpa atribut tertentu
    ProductFactory().make()                          # objek saja, tidak disimpan
    await ProductFactory().acreate()                 # versi async

`n` adalah nomor urut (1, 2, 3, ...) per factory, berguna untuk nilai unik seperti email.
"""

import asyncio
import copy
import itertools
from collections.abc import Coroutine
from typing import Any, ClassVar, Self

from .database import Base, SessionLocal


def _run[T](coro: Coroutine[Any, Any, T]) -> T:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    coro.close()
    raise RuntimeError(
        "create()/create_many() tidak bisa dipanggil di dalam fungsi async; "
        "gunakan await acreate()/acreate_many()."
    )


class Factory[ModelT: Base]:
    model: ClassVar[type[Any]]
    _counter: ClassVar[itertools.count]

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        cls._counter = itertools.count(1)

    def __init__(self) -> None:
        self._state: dict[str, Any] = {}

    def definition(self, n: int) -> dict[str, Any]:
        """Atribut bawaan untuk data ke-n. Wajib di-override."""
        raise NotImplementedError(f"{type(self).__name__} belum mendefinisikan definition()")

    def state(self, **attributes: Any) -> Self:
        """Salinan factory dengan atribut tambahan (dipakai untuk membuat 'state')."""
        clone = copy.copy(self)
        clone._state = {**self._state, **attributes}
        return clone

    def attributes(self, **overrides: Any) -> dict[str, Any]:
        return {**self.definition(next(self._counter)), **self._state, **overrides}

    def make(self, **overrides: Any) -> ModelT:
        return self.model(**self.attributes(**overrides))

    async def acreate_many(self, count: int, **overrides: Any) -> list[ModelT]:
        objects = [self.make(**overrides) for _ in range(count)]
        async with SessionLocal() as db:
            db.add_all(objects)
            await db.commit()
        return objects

    async def acreate(self, **overrides: Any) -> ModelT:
        return (await self.acreate_many(1, **overrides))[0]

    def create_many(self, count: int, **overrides: Any) -> list[ModelT]:
        return _run(self.acreate_many(count, **overrides))

    def create(self, **overrides: Any) -> ModelT:
        return _run(self.acreate(**overrides))
