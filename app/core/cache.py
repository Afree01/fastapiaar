"""Cache sederhana.

    from app.core.cache import cache

    await cache.set("kurs:usd", 16_250, ttl=600)     # simpan 10 menit
    await cache.get("kurs:usd")                       # -> 16250, atau None jika tidak ada
    await cache.delete("kurs:usd")

    # Ambil dari cache; jika belum ada, hitung lalu simpan
    stats = await cache.remember("dashboard:stats", 300, hitung_statistik)

Nilai harus bisa diubah ke JSON (dict, list, str, angka, bool, None). Untuk model
Pydantic simpan `model.model_dump(mode="json")`; objek ORM jangan disimpan langsung.

Driver (CACHE_DRIVER):
    memory   : di memori proses (cepat; hilang saat restart; tiap worker punya sendiri)
    database : di tabel `cache` (dipakai bersama semua worker, bertahan saat restart)
"""

import asyncio
import inspect
import json
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

import typer
from sqlalchemy import String, Text, delete
from sqlalchemy.orm import Mapped, mapped_column

from .config import settings
from .database import Base, SessionLocal, engine
from .types import UTCDateTime

_DEFAULT: Any = object()  # penanda "ttl tidak disebut"; None berarti selamanya


def _encode(value: Any) -> str:
    try:
        return json.dumps(value)
    except TypeError as exc:
        raise TypeError(
            "Nilai cache harus bisa diubah ke JSON (dict, list, str, angka, bool, None). "
            f"Detail: {exc}"
        ) from None


# ------------------------------------------------------------------- Stores


class CacheStore(Protocol):
    async def get(self, key: str) -> str | None: ...
    async def put(self, key: str, value: str, ttl: int | None) -> None: ...
    async def forget(self, key: str) -> bool: ...
    async def flush(self) -> None: ...


class MemoryStore:
    _SWEEP_EVERY = 1000

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._data: dict[str, tuple[str, float | None]] = {}
        self._writes = 0

    def _alive(self, key: str) -> tuple[str, float | None] | None:
        entry = self._data.get(key)
        if entry is not None and entry[1] is not None and entry[1] <= self._clock():
            del self._data[key]
            return None
        return entry

    async def get(self, key: str) -> str | None:
        entry = self._alive(key)
        return entry[0] if entry else None

    async def put(self, key: str, value: str, ttl: int | None) -> None:
        expires = None if ttl is None else self._clock() + ttl
        self._data[key] = (value, expires)
        self._writes += 1
        if self._writes % self._SWEEP_EVERY == 0:  # buang yang kedaluwarsa agar memori tidak bocor
            for k in list(self._data):
                self._alive(k)

    async def forget(self, key: str) -> bool:
        return self._data.pop(key, None) is not None

    async def flush(self) -> None:
        self._data.clear()


class CacheEntry(Base):
    __tablename__ = "cache"

    key: Mapped[str] = mapped_column(String(255), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)


class DatabaseStore:
    async def get(self, key: str) -> str | None:
        async with SessionLocal() as db:
            entry = await db.get(CacheEntry, key)
            if entry is None:
                return None
            if entry.expires_at is not None and entry.expires_at <= datetime.now(UTC):
                await db.delete(entry)
                await db.commit()
                return None
            return entry.value

    async def put(self, key: str, value: str, ttl: int | None) -> None:
        expires_at = None if ttl is None else datetime.now(UTC) + timedelta(seconds=ttl)
        async with SessionLocal() as db:
            await db.merge(CacheEntry(key=key, value=value, expires_at=expires_at))
            await db.commit()

    async def forget(self, key: str) -> bool:
        async with SessionLocal() as db:
            result = await db.execute(delete(CacheEntry).where(CacheEntry.key == key))
            await db.commit()
            return result.rowcount > 0

    async def flush(self) -> None:
        async with SessionLocal() as db:
            await db.execute(delete(CacheEntry))
            await db.commit()

    async def prune(self) -> int:
        """Hapus entri yang sudah kedaluwarsa. Mengembalikan jumlahnya."""
        async with SessionLocal() as db:
            result = await db.execute(
                delete(CacheEntry).where(CacheEntry.expires_at <= datetime.now(UTC))
            )
            await db.commit()
            return result.rowcount


# ------------------------------------------------------------------ Manager


class CacheManager:
    def __init__(self) -> None:
        self._memory = MemoryStore()
        self._database = DatabaseStore()
        self._locks: dict[str, asyncio.Lock] = {}

    def store(self) -> CacheStore:
        driver = settings.CACHE_DRIVER.lower()
        if driver == "memory":
            return self._memory
        if driver == "database":
            return self._database
        raise RuntimeError(f"CACHE_DRIVER tidak dikenal: {driver!r}. Pilihan: memory, database")

    def _key(self, key: str) -> str:
        return f"{settings.CACHE_PREFIX}{key}"

    def _ttl(self, ttl: int | None) -> int | None:
        return settings.CACHE_TTL if ttl is _DEFAULT else ttl

    async def get(self, key: str, default: Any = None) -> Any:
        raw = await self.store().get(self._key(key))
        return default if raw is None else json.loads(raw)

    async def has(self, key: str) -> bool:
        return await self.store().get(self._key(key)) is not None

    async def set(self, key: str, value: Any, ttl: int | None = _DEFAULT) -> None:
        """Simpan nilai. `ttl` dalam detik; None = tanpa batas waktu."""
        await self.store().put(self._key(key), _encode(value), self._ttl(ttl))

    async def delete(self, key: str) -> bool:
        return await self.store().forget(self._key(key))

    async def clear(self) -> None:
        await self.store().flush()

    async def remember(
        self,
        key: str,
        ttl: int | None,
        factory: Callable[[], Any] | Callable[[], Awaitable[Any]],
    ) -> Any:
        """Kembalikan nilai dari cache, atau jalankan `factory`, simpan, lalu kembalikan.

        Permintaan bersamaan untuk key yang sama hanya menjalankan `factory` sekali.
        """
        store, full_key = self.store(), self._key(key)
        raw = await store.get(full_key)
        if raw is not None:
            return json.loads(raw)

        lock = self._locks.setdefault(full_key, asyncio.Lock())
        try:
            async with lock:
                raw = await store.get(full_key)  # mungkin sudah diisi saat menunggu lock
                if raw is not None:
                    return json.loads(raw)
                value = factory()
                if inspect.isawaitable(value):
                    value = await value
                encoded = _encode(value)
                await store.put(full_key, encoded, self._ttl(ttl))
        finally:
            self._locks.pop(full_key, None)
        return json.loads(encoded)  # sama persis dengan yang akan dibaca dari cache nanti


cache = CacheManager()


# ---------------------------------------------------------------------- CLI


def register_commands(cli: typer.Typer) -> None:
    def run(coro):
        async def wrapper():
            try:
                return await coro
            finally:
                await engine.dispose()

        return asyncio.run(wrapper())

    @cli.command("cache:clear")
    def cache_clear():
        """Kosongkan cache (driver database; driver memory hilang sendiri saat restart)."""
        run(cache.clear())
        typer.secho(f"Cache dikosongkan (driver: {settings.CACHE_DRIVER}).", fg="green")

    @cli.command("cache:prune")
    def cache_prune():
        """Hapus entri cache database yang sudah kedaluwarsa."""
        typer.echo(f"{run(DatabaseStore().prune())} entri kedaluwarsa dihapus.")
