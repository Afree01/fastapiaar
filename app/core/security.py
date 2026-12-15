"""Alat keamanan generik: hash password, JWT access token, refresh token, bearer token.

Tidak mengenal model User; logika login ada di modul aplikasi (modules/auth).
"""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from functools import cache
from typing import Annotated, Any

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash

from .config import settings
from .exceptions import UnauthorizedError

MIN_SECRET_KEY_LENGTH = 32

_password_hash = PasswordHash.recommended()  # Argon2


def check_secret_key() -> None:
    if len(settings.SECRET_KEY) < MIN_SECRET_KEY_LENGTH:
        raise RuntimeError(
            f"SECRET_KEY belum diatur atau terlalu pendek (minimal {MIN_SECRET_KEY_LENGTH} "
            "karakter). Jalankan: python manage.py key:generate"
        )


# ------------------------------------------------------------------ Password


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


@cache
def _dummy_hash() -> str:
    return _password_hash.hash(secrets.token_urlsafe(16))


def verify_password(password: str, hashed: str | None) -> tuple[bool, str | None]:
    """Cek password. Mengembalikan (cocok, hash_baru_jika_perlu_diperbarui).

    Jika `hashed` None (user tidak ditemukan), hash dummy tetap diperiksa agar waktu
    respons sama, sehingga penyerang tidak bisa menebak email mana yang terdaftar.
    """
    if hashed is None:
        _password_hash.verify(password, _dummy_hash())
        return False, None
    return _password_hash.verify_and_update(password, hashed)


# -------------------------------------------------------------- Access token


def create_access_token(subject: str | int) -> tuple[str, int]:
    """Buat JWT access token. Mengembalikan (token, masa_berlaku_dalam_detik)."""
    check_secret_key()
    expires_in = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    now = datetime.now(UTC)
    payload = {
        "sub": str(subject),
        "type": "access",
        "iat": now,
        "exp": now + timedelta(seconds=expires_in),
    }
    token = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, expires_in


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
    except jwt.ExpiredSignatureError:
        raise UnauthorizedError("Sesi telah berakhir, silakan login kembali") from None
    except jwt.InvalidTokenError:
        raise UnauthorizedError("Token tidak valid") from None

    if payload.get("type") != "access":
        raise UnauthorizedError("Token tidak valid")
    return payload


# ------------------------------------------------------------- Refresh token


def generate_token(nbytes: int = 32) -> str:
    """Token acak yang aman untuk URL (mis. reset password)."""
    return secrets.token_urlsafe(nbytes)


def generate_refresh_token() -> str:
    return generate_token(48)


def hash_token(token: str) -> str:
    """Refresh token disimpan sebagai hash SHA-256, bukan teks aslinya."""
    return hashlib.sha256(token.encode()).hexdigest()


def refresh_token_expiry() -> datetime:
    return datetime.now(UTC) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)


# -------------------------------------------------------------- Bearer token

_bearer = HTTPBearer(auto_error=False, description="Access token dari POST /auth/login")


async def _bearer_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> str:
    if credentials is None:
        raise UnauthorizedError()
    return credentials.credentials


# Shortcut dependency: isi header "Authorization: Bearer <token>", atau 401.
BearerToken = Annotated[str, Depends(_bearer_token)]
