from functools import lru_cache
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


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
    # Alamat publik aplikasi, dipakai untuk membuat tautan di email.
    APP_URL: str = "http://127.0.0.1:8000"
    API_PREFIX: str = "/api"

    # Struktur proyek (dipakai framework, jadi tidak di-hardcode di core)
    APP_IMPORT: str = "app.main:app"
    MODULES_PACKAGE: str = "app.modules"
    MIGRATIONS_DIR: str = "migrations"

    # View (halaman HTML) dan file statis
    VIEWS_DIR: str = "app/templates/views"
    STATIC_DIR: str = "app/static"
    STATIC_URL: str = "/static"

    # Dependency yang dipasang di router hasil make:module ("modul:nama").
    # Kosongkan agar modul baru dibuat tanpa proteksi login.
    MODULE_AUTH_DEPENDENCY: str = "app.modules.auth.dependencies:require_login"

    # Keamanan. SECRET_KEY wajib diisi: python manage.py key:generate
    SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    # Lupa password. PASSWORD_RESET_URL kosong = halaman bawaan {APP_URL}/reset-password.
    # Isi untuk frontend sendiri, wajib memuat {token}, mis. https://app.example.com/reset?token={token}
    PASSWORD_RESET_URL: str = ""
    PASSWORD_RESET_EXPIRE_MINUTES: int = 60
    PASSWORD_RESET_THROTTLE_SECONDS: int = 60  # jeda minimal antar email reset per akun

    # Rate limiting. Format: "<jumlah>/<second|minute|hour|day>"
    RATE_LIMIT_ENABLED: bool = True
    AUTH_RATE_LIMIT: str = "5/minute"

    # CORS. Daftar origin dipisah koma, mis. "http://localhost:5173,https://app.com".
    # Kosong = CORS nonaktif (hanya request dari origin yang sama).
    CORS_ORIGINS: Annotated[list[str], NoDecode] = []
    CORS_ALLOW_CREDENTIALS: bool = False

    # Mail. Driver: "log" (tampilkan di console, untuk development) atau "smtp"
    MAIL_DRIVER: str = "log"
    MAIL_HOST: str = "localhost"
    MAIL_PORT: int = 587
    MAIL_USERNAME: str = ""
    MAIL_PASSWORD: str = ""
    MAIL_ENCRYPTION: str = "starttls"  # starttls | ssl | none
    MAIL_TIMEOUT: int = 30
    MAIL_FROM_ADDRESS: str = "noreply@example.com"
    MAIL_FROM_NAME: str = ""  # kosong = APP_NAME
    MAIL_TEMPLATES_DIR: str = "app/templates/mail"

    # Queue. Driver: "sync" (langsung dijalankan, tanpa worker) atau "database"
    # (disimpan di tabel jobs, dijalankan oleh: python manage.py queue:work)
    QUEUE_DRIVER: str = "sync"
    # Job yang dipegang worker lebih lama dari ini dianggap macet dan dijalankan ulang.
    # Harus lebih besar dari timeout task terlama.
    QUEUE_RETRY_AFTER: int = 90

    # Cache. Driver: "memory" (per proses, hilang saat restart) atau "database"
    CACHE_DRIVER: str = "memory"
    CACHE_TTL: int = 3600  # detik, dipakai jika ttl tidak disebut
    CACHE_PREFIX: str = ""

    # Pagination
    PAGINATION_PER_PAGE: int = 15
    PAGINATION_MAX_PER_PAGE: int = 100

    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///./database.db"
    DB_ECHO: bool = False

    @field_validator("PASSWORD_RESET_URL")
    @classmethod
    def _check_reset_url(cls, value: str) -> str:
        if value and "{token}" not in value:
            raise ValueError("PASSWORD_RESET_URL harus memuat {token}")
        return value

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            # Garis miring di akhir dibuang: browser mengirim origin tanpa "/".
            return [o.strip().rstrip("/") for o in value.split(",") if o.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
