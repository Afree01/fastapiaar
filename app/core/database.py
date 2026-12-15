from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy import MetaData, event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from .config import settings


def enable_sqlite_foreign_keys(engine: AsyncEngine) -> None:
    """SQLite mengabaikan FOREIGN KEY (termasuk ON DELETE CASCADE) kecuali diaktifkan.

    Sengaja TIDAK dipakai pada engine migration: batch mode Alembic membuat ulang
    tabel, dan dengan foreign key aktif hal itu bisa memicu cascade delete.
    """
    if engine.dialect.name != "sqlite":
        return

    @event.listens_for(engine.sync_engine, "connect")
    def _on_connect(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


engine = create_async_engine(settings.DATABASE_URL, echo=settings.DB_ECHO)
enable_sqlite_foreign_keys(engine)

SessionLocal = async_sessionmaker(engine, expire_on_commit=False)

# Nama constraint yang konsisten. Wajib agar migration bisa mengubah/menghapus
# constraint, terutama di SQLite (batch mode).
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Base class untuk semua model ORM."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


async def get_db() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session


# Shortcut dependency: cukup tulis `db: DBSession` di parameter endpoint.
DBSession = Annotated[AsyncSession, Depends(get_db)]
