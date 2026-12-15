from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Konfigurasi aplikasi, dibaca dari environment variable / file .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Aplikasi
    APP_NAME: str = "FastAPI AAR"
    APP_ENV: str = "local"
    APP_DEBUG: bool = True
    API_PREFIX: str = "/api"

    # Struktur proyek (dipakai framework, jadi tidak di-hardcode di core)
    APP_IMPORT: str = "app.main:app"
    MODULES_PACKAGE: str = "app.modules"
    MIGRATIONS_DIR: str = "migrations"

    # Keamanan. SECRET_KEY wajib diisi: python manage.py key:generate
    SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    # Pagination
    PAGINATION_PER_PAGE: int = 15
    PAGINATION_MAX_PER_PAGE: int = 100

    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///./database.db"
    DB_ECHO: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
