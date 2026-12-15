"""Environment Alembic. Logikanya ada di framework, file ini cukup memanggilnya."""

from app.core.migrations import run_migrations

run_migrations()
