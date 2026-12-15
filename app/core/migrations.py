"""Migration database berbasis Alembic.

Bagian atas dipakai CLI (make:migration, migrate, ...).
`run_migrations()` dipanggil oleh migrations/env.py saat Alembic berjalan.
"""

import asyncio
import shutil
from pathlib import Path

from alembic import command, context
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import Script, ScriptDirectory
from sqlalchemy import pool
from sqlalchemy.engine import Connection, make_url
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.types import TypeDecorator

from . import cache, queue  # noqa: F401  (mendaftarkan tabel cache, jobs, failed_jobs)
from .config import settings
from .database import Base
from .discovery import import_models
from .generators import TEMPLATES_DIR, render, write

# Nama file ala Laravel: 2026_12_15_103000_create_products_table.py
FILE_TEMPLATE = "%%(year)d_%%(month).2d_%%(day).2d_%%(hour).2d%%(minute).2d%%(second).2d_%%(slug)s"


# --------------------------------------------------------------------------- CLI


def migrations_dir() -> Path:
    return Path(settings.MIGRATIONS_DIR)


def ensure_initialized() -> bool:
    """Buat folder migrations jika belum ada. Mengembalikan True jika baru dibuat."""
    directory = migrations_dir()
    if (directory / "env.py").exists():
        return False

    versions = directory / "versions"
    versions.mkdir(parents=True, exist_ok=True)
    (versions / ".gitkeep").touch()
    write(directory / "env.py", render(TEMPLATES_DIR / "migrations" / "env.py.tpl"))
    shutil.copyfile(TEMPLATES_DIR / "migrations" / "script.py.mako", directory / "script.py.mako")
    return True


def alembic_config(**attributes) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(migrations_dir()))
    cfg.set_main_option("file_template", FILE_TEMPLATE)
    cfg.set_main_option("path_separator", "os")
    cfg.attributes.update(attributes)
    return cfg


def make_migration(message: str, autogenerate: bool = True) -> Script | None:
    """Buat file migration. Mengembalikan None jika tidak ada perubahan model."""
    ensure_initialized()
    cfg = alembic_config(skip_empty=autogenerate)
    result = command.revision(cfg, message=message, autogenerate=autogenerate)
    return result if isinstance(result, Script) else None


def status() -> list[tuple[Script, bool]]:
    """Daftar semua migration (lama -> baru) beserta status sudah dijalankan atau belum."""
    ensure_initialized()
    scripts = ScriptDirectory.from_config(alembic_config())
    heads = asyncio.run(_current_heads())
    applied = {rev.revision for rev in scripts.iterate_revisions(heads, "base")} if heads else set()
    ordered = reversed(list(scripts.walk_revisions()))
    return [(rev, rev.revision in applied) for rev in ordered]


def upgrade() -> list[Script]:
    """Jalankan semua migration yang belum dijalankan. Mengembalikan yang baru dijalankan."""
    before = _applied()
    command.upgrade(alembic_config(), "head")
    return [rev for rev, done in status() if done and rev.revision not in before]


def downgrade(steps: int = 1) -> list[Script]:
    """Batalkan `steps` migration terakhir. Mengembalikan yang dibatalkan (terbaru dulu)."""
    before = status()
    applied = [rev for rev, done in before if done]
    if not applied:
        return []
    steps = min(steps, len(applied))
    command.downgrade(alembic_config(), f"-{steps}")
    after = _applied()
    return [rev for rev in reversed(applied) if rev.revision not in after]


def _applied() -> set[str]:
    return {rev.revision for rev, done in status() if done}


async def _current_heads() -> tuple[str, ...]:
    engine = create_async_engine(settings.DATABASE_URL, poolclass=pool.NullPool)
    try:
        async with engine.connect() as conn:
            return await conn.run_sync(
                lambda sync_conn: MigrationContext.configure(sync_conn).get_current_heads()
            )
    finally:
        await engine.dispose()


# ----------------------------------------------------------------- Alembic env


def _is_sqlite() -> bool:
    return make_url(settings.DATABASE_URL).get_backend_name() == "sqlite"


def _skip_empty(ctx, revision, directives) -> None:
    """Jangan buat file migration kosong saat autogenerate tidak menemukan perubahan."""
    if ctx.config.attributes.get("skip_empty") and directives[0].upgrade_ops.is_empty():
        directives[:] = []


def _render_item(type_: str, obj, autogen_context) -> str | bool:
    """Tulis tipe kustom (TypeDecorator) sebagai tipe SQLAlchemy dasarnya.

    Contoh: UTCDateTime -> sa.DateTime(timezone=True). File migration jadi tidak
    bergantung pada core, dan tetap valid kalau core dipindah menjadi package.
    """
    if type_ == "type" and isinstance(obj, TypeDecorator):
        return f"sa.{obj.impl_instance!r}"
    return False


def _configure(**kwargs) -> None:
    context.configure(
        target_metadata=Base.metadata,
        render_as_batch=_is_sqlite(),  # SQLite tidak mendukung sebagian besar ALTER TABLE
        compare_type=True,
        render_item=_render_item,
        process_revision_directives=_skip_empty,
        **kwargs,
    )


def _run_sync(connection: Connection) -> None:
    _configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()


async def _run_online() -> None:
    engine = create_async_engine(settings.DATABASE_URL, poolclass=pool.NullPool)
    try:
        async with engine.connect() as conn:
            await conn.run_sync(_run_sync)
    finally:
        await engine.dispose()


def run_migrations() -> None:
    import_models(settings.MODULES_PACKAGE)

    if context.is_offline_mode():
        _configure(
            url=settings.DATABASE_URL,
            literal_binds=True,
            dialect_opts={"paramstyle": "named"},
        )
        with context.begin_transaction():
            context.run_migrations()
    else:
        asyncio.run(_run_online())
