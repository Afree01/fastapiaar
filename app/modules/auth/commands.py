"""Perintah CLI modul auth: python manage.py auth:prune-tokens"""

import asyncio

import typer

from app.core.database import SessionLocal, engine

from .repository import PasswordResetTokenRepository, RefreshTokenRepository


def register(cli: typer.Typer) -> None:
    @cli.command("auth:prune-tokens")
    def prune_tokens():
        """Hapus refresh token kedaluwarsa/dicabut dan token reset password kedaluwarsa."""

        async def run() -> tuple[int, int]:
            try:
                async with SessionLocal() as db:
                    refresh = await RefreshTokenRepository(db).delete_unusable()
                    resets = await PasswordResetTokenRepository(db).delete_expired()
                    await db.commit()
                    return refresh, resets
            finally:
                await engine.dispose()

        refresh, resets = asyncio.run(run())
        typer.secho(
            f"{refresh} refresh token dan {resets} token reset password dihapus.",
            fg=typer.colors.GREEN,
        )
