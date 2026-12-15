import secrets
from pathlib import Path
from typing import Annotated, NoReturn

import typer
from alembic.util import CommandError

from . import cache, mail, migrations, queue
from .config import settings
from .discovery import iter_module_files
from .generators import GeneratorError, make_module
from .naming import InvalidNameError, ModuleNames


def _fail(message: str) -> NoReturn:
    typer.secho(f"Error: {message}", fg=typer.colors.RED, err=True)
    raise typer.Exit(1)


def _rel(path: str | Path) -> str:
    path = Path(path)
    try:
        return str(path.resolve().relative_to(Path.cwd()))
    except ValueError:
        return str(path)


def create_cli() -> typer.Typer:
    cli = typer.Typer(
        help=f"CLI {settings.APP_NAME}",
        no_args_is_help=True,
        add_completion=False,
    )

    @cli.command("serve")
    def serve(
        host: Annotated[str, typer.Option(help="Alamat host")] = "127.0.0.1",
        port: Annotated[int, typer.Option(help="Port")] = 8000,
        reload: Annotated[
            bool | None,
            typer.Option(
                "--reload/--no-reload",
                help="Auto-reload saat kode berubah (default: mengikuti APP_DEBUG)",
            ),
        ] = None,
    ):
        """Jalankan server aplikasi."""
        import uvicorn

        uvicorn.run(
            settings.APP_IMPORT,
            host=host,
            port=port,
            reload=settings.APP_DEBUG if reload is None else reload,
        )

    @cli.command("make:module")
    def make_module_cmd(
        name: Annotated[str, typer.Argument(help="Nama tunggal, mis. product atau OrderItem")],
        plural: Annotated[
            str | None,
            typer.Option(help="Bentuk jamak manual, jika aturan otomatis kurang tepat"),
        ] = None,
        public: Annotated[
            bool, typer.Option(help="Endpoint bisa diakses tanpa login (default: wajib login)")
        ] = False,
    ):
        """Buat modul baru: router, schemas, models, service, repository."""
        try:
            names = ModuleNames.from_input(name, plural)
            created = make_module(names, public=public)
        except (InvalidNameError, GeneratorError) as exc:
            _fail(str(exc))

        protected = not public and bool(settings.MODULE_AUTH_DEPENDENCY.strip())
        typer.secho(f"Modul '{names.module}' dibuat:", fg=typer.colors.GREEN)
        for path in created:
            typer.echo(f"  {_rel(path)}")
        typer.echo(f"\nEndpoint : {settings.API_PREFIX}/{names.url}")
        typer.echo(f"Akses    : {'wajib login' if protected else 'PUBLIK (tanpa login)'}")
        typer.echo(f"Tabel    : {names.table}")
        typer.echo(
            f'\nLangkah berikutnya: python manage.py make:migration "create {names.table} table"'
        )

    @cli.command("make:migration")
    def make_migration_cmd(
        message: Annotated[str, typer.Argument(help='Deskripsi, mis. "create products table"')],
        empty: Annotated[
            bool, typer.Option(help="Buat file kosong tanpa mendeteksi perubahan model")
        ] = False,
    ):
        """Buat file migration dari perubahan model."""
        if migrations.ensure_initialized():
            typer.echo(f"Folder migration dibuat: {_rel(migrations.migrations_dir())}")

        try:
            script = migrations.make_migration(message, autogenerate=not empty)
        except CommandError as exc:
            if "not up to date" in str(exc):
                _fail(
                    "Masih ada migration yang belum dijalankan. "
                    "Jalankan 'python manage.py migrate' dulu, lalu ulangi perintah ini."
                )
            _fail(str(exc))
        if script is None:
            typer.secho("Tidak ada perubahan model. File migration tidak dibuat.", fg="yellow")
            return
        typer.secho(f"Migration dibuat: {_rel(script.path)}", fg=typer.colors.GREEN)

    @cli.command("migrate")
    def migrate_cmd():
        """Jalankan semua migration yang belum dijalankan."""
        ran = migrations.upgrade()
        if not ran:
            typer.echo("Tidak ada migration yang perlu dijalankan.")
            return
        for script in ran:
            typer.secho(f"Migrated : {Path(script.path).stem}", fg=typer.colors.GREEN)

    @cli.command("migrate:rollback")
    def rollback_cmd(
        step: Annotated[int, typer.Option(min=1, help="Jumlah migration yang dibatalkan")] = 1,
    ):
        """Batalkan migration terakhir."""
        undone = migrations.downgrade(step)
        if not undone:
            typer.echo("Tidak ada migration untuk di-rollback.")
            return
        for script in undone:
            typer.secho(f"Rolled back : {Path(script.path).stem}", fg=typer.colors.YELLOW)

    @cli.command("key:generate")
    def key_generate_cmd(
        force: Annotated[bool, typer.Option(help="Ganti SECRET_KEY yang sudah ada")] = False,
        show: Annotated[bool, typer.Option(help="Hanya tampilkan, tidak menulis ke .env")] = False,
    ):
        """Buat SECRET_KEY acak dan simpan ke file .env."""
        key = secrets.token_urlsafe(64)
        if show:
            typer.echo(key)
            return

        env_file = Path(".env")
        lines = env_file.read_text(encoding="utf-8").splitlines() if env_file.exists() else []
        index = next((i for i, line in enumerate(lines) if line.startswith("SECRET_KEY=")), None)

        if index is not None and lines[index].split("=", 1)[1].strip() and not force:
            _fail(
                "SECRET_KEY sudah ada di .env. Gunakan --force untuk menggantinya "
                "(semua user akan ter-logout)."
            )
        if index is None:
            lines.append(f"SECRET_KEY={key}")
        else:
            lines[index] = f"SECRET_KEY={key}"

        env_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        typer.secho("SECRET_KEY disimpan ke .env", fg=typer.colors.GREEN)

    @cli.command("migrate:status")
    def status_cmd():
        """Tampilkan status setiap migration."""
        rows = migrations.status()
        if not rows:
            typer.echo("Belum ada migration.")
            return
        for script, done in rows:
            label, color = ("Ran    ", typer.colors.GREEN) if done else ("Pending", "yellow")
            typer.echo(typer.style(f"[{label}] ", fg=color) + Path(script.path).stem)

    # Perintah dari komponen core lain
    for register_core_commands in (
        cache.register_commands,
        mail.register_commands,
        queue.register_commands,
    ):
        register_core_commands(cli)

    # Perintah tambahan dari modul: modules/<modul>/commands.py dengan fungsi register(cli)
    for _, module in iter_module_files(settings.MODULES_PACKAGE, "commands"):
        register = getattr(module, "register", None)
        if callable(register):
            register(cli)

    return cli
