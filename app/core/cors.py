from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings


def register_cors(app: FastAPI) -> None:
    """Aktifkan CORS jika CORS_ORIGINS diisi."""
    if not settings.CORS_ORIGINS:
        return
    if "*" in settings.CORS_ORIGINS and settings.CORS_ALLOW_CREDENTIALS:
        raise RuntimeError(
            "CORS_ORIGINS='*' tidak boleh digabung dengan CORS_ALLOW_CREDENTIALS=true. "
            "Sebutkan origin-nya satu per satu."
        )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=settings.CORS_ALLOW_CREDENTIALS,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Retry-After"],
    )
