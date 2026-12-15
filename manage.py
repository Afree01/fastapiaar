"""Pintu masuk CLI proyek. Contoh: python manage.py make:module product"""

from app.core.cli import create_cli

cli = create_cli()

if __name__ == "__main__":
    cli()
