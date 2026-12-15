"""Perintah CLI modul user: python manage.py user:create"""

import asyncio
from typing import Annotated

import typer
from pydantic import ValidationError

from app.core.database import SessionLocal, engine
from app.core.exceptions import AppError
from app.core.validation import translate

from .models import Role
from .schemas import UserCreate
from .service import UserService


def register(cli: typer.Typer) -> None:
    @cli.command("user:create")
    def create_user(
        name: Annotated[str, typer.Option(prompt="Nama")],
        email: Annotated[str, typer.Option(prompt="Email")],
        password: Annotated[
            str, typer.Option(prompt="Password", hide_input=True, confirmation_prompt=True)
        ],
        admin: Annotated[bool, typer.Option(help="Jadikan admin")] = False,
    ):
        """Buat user baru. Tambahkan --admin untuk membuat admin."""
        try:
            data = UserCreate(
                name=name,
                email=email,
                password=password,
                role=Role.ADMIN if admin else Role.USER,
            )
        except ValidationError as exc:
            for error in exc.errors():
                field = ".".join(str(part) for part in error["loc"])
                typer.secho(f"Error {field}: {translate(error)}", fg=typer.colors.RED, err=True)
            raise typer.Exit(1) from None

        async def run():
            try:
                async with SessionLocal() as db:
                    return await UserService(db).create(data)
            finally:
                await engine.dispose()

        try:
            user = asyncio.run(run())
        except AppError as exc:
            typer.secho(f"Error: {exc.message}", fg=typer.colors.RED, err=True)
            raise typer.Exit(1) from None

        typer.secho(f"User dibuat: {user.email} (role: {user.role})", fg=typer.colors.GREEN)
