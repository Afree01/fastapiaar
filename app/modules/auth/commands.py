"""Perintah CLI modul auth: python manage.py auth:prune-tokens"""

import asyncio

import typer

from app.core.database import SessionLocal, engine

from .repository import RefreshTokenRepository


def register(cli: typer.Typer) -> None:
    @cli.command("auth:prune-tokens")
    def prune_tokens():
        """Hapus refresh token yang sudah kedaluwarsa atau dicabut."""

        async def run() -> int:
            try:
                async with SessionLocal() as db:
                    count = await RefreshTokenRepository(db).delete_unusable()
                    await db.commit()
                    return count
            finally:
                await engine.dispose()

        typer.secho(f"{asyncio.run(run())} refresh token dihapus.", fg=typer.colors.GREEN)
