"""Exception aplikasi dan handler-nya.

Lempar exception ini dari service/repository; handler mengubahnya menjadi
response JSON `{"detail": "..."}` dengan status code yang sesuai, sama seperti
format error bawaan FastAPI.

Untuk browser yang membuka halaman web (bukan `API_PREFIX`), error ditampilkan sebagai
halaman HTML dari template `errors/<kode>.html` atau `errors/default.html`.
"""

import logging

from fastapi import FastAPI, Request, status
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

from .validation import validation_error_handler
from .views import render_error, wants_html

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


HTTP_MESSAGES = {
    404: "Halaman tidak ditemukan",
    405: "Metode tidak diizinkan",
}


def _error_response(
    request: Request,
    status_code: int,
    message: str,
    headers: dict[str, str] | None = None,
) -> Response:
    if wants_html(request):
        html = render_error(request, status_code, message, headers)
        if html is not None:
            return html
    return JSONResponse({"detail": message}, status_code=status_code, headers=headers)


async def _app_error_handler(request: Request, exc: AppError) -> Response:
    return _error_response(request, exc.status_code, exc.message, exc.headers)


async def _http_error_handler(request: Request, exc: StarletteHTTPException) -> Response:
    # Error dari FastAPI/Starlette sendiri, mis. URL tidak ada (404) atau metode salah (405).
    if wants_html(request):
        message = HTTP_MESSAGES.get(exc.status_code, str(exc.detail))
        html = render_error(request, exc.status_code, message, exc.headers)
        if html is not None:
            return html
    return await http_exception_handler(request, exc)


async def _integrity_error_handler(request: Request, exc: IntegrityError) -> Response:
    # Misalnya pelanggaran UNIQUE atau FOREIGN KEY. Detail SQL tidak dibocorkan ke client.
    logger.warning("IntegrityError: %s", exc.orig)
    return _error_response(request, status.HTTP_409_CONFLICT, ConflictError.message)


async def _unhandled_error_handler(request: Request, exc: Exception) -> Response:
    # Hanya aktif saat APP_DEBUG=false; saat debug, Starlette menampilkan traceback.
    logger.exception("Unhandled error", exc_info=exc)
    return _error_response(
        request, status.HTTP_500_INTERNAL_SERVER_ERROR, "Terjadi kesalahan pada server"
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(AppError, _app_error_handler)
    app.add_exception_handler(StarletteHTTPException, _http_error_handler)
    app.add_exception_handler(IntegrityError, _integrity_error_handler)
    app.add_exception_handler(Exception, _unhandled_error_handler)
