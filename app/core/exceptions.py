"""Exception aplikasi dan handler-nya.

Lempar exception ini dari service/repository; handler mengubahnya menjadi
response JSON `{"detail": "..."}` dengan status code yang sesuai, sama seperti
format error bawaan FastAPI.
"""

import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from .validation import validation_error_handler

logger = logging.getLogger(__name__)


class AppError(Exception):
    status_code: int = status.HTTP_400_BAD_REQUEST
    message: str = "Permintaan tidak valid"
    headers: dict[str, str] | None = None

    def __init__(self, message: str | None = None):
        self.message = message or self.message
        super().__init__(self.message)


class BadRequestError(AppError):
    pass


class UnauthorizedError(AppError):
    status_code = status.HTTP_401_UNAUTHORIZED
    message = "Silakan login terlebih dahulu"
    headers = {"WWW-Authenticate": "Bearer"}


class ForbiddenError(AppError):
    status_code = status.HTTP_403_FORBIDDEN
    message = "Anda tidak memiliki akses"


class NotFoundError(AppError):
    status_code = status.HTTP_404_NOT_FOUND
    message = "Data tidak ditemukan"


class ConflictError(AppError):
    status_code = status.HTTP_409_CONFLICT
    message = "Data bertentangan dengan data yang sudah ada"


class TooManyRequestsError(AppError):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    message = "Terlalu banyak percobaan, coba lagi nanti"

    def __init__(self, message: str | None = None, *, retry_after: int | None = None):
        if message is None and retry_after:
            message = f"Terlalu banyak percobaan. Coba lagi dalam {retry_after} detik."
        super().__init__(message)
        if retry_after:
            self.headers = {"Retry-After": str(retry_after)}


async def _app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse({"detail": exc.message}, status_code=exc.status_code, headers=exc.headers)


async def _integrity_error_handler(request: Request, exc: IntegrityError) -> JSONResponse:
    # Misalnya pelanggaran UNIQUE atau FOREIGN KEY. Detail SQL tidak dibocorkan ke client.
    logger.warning("IntegrityError: %s", exc.orig)
    return JSONResponse({"detail": ConflictError.message}, status_code=status.HTTP_409_CONFLICT)


async def _unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    # Hanya aktif saat APP_DEBUG=false; saat debug, Starlette menampilkan traceback.
    logger.exception("Unhandled error", exc_info=exc)
    return JSONResponse(
        {"detail": "Terjadi kesalahan pada server"},
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(AppError, _app_error_handler)
    app.add_exception_handler(IntegrityError, _integrity_error_handler)
    app.add_exception_handler(Exception, _unhandled_error_handler)
