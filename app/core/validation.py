"""Terjemahan pesan error validasi (422) ke Bahasa Indonesia.

Struktur response tetap sama dengan bawaan FastAPI; hanya `msg` yang diganti:
    {"detail": [{"type": "missing", "loc": ["body", "name"], "msg": "Wajib diisi", ...}]}

Pesan dipilih berdasarkan `type` error Pydantic. Placeholder seperti {min_length}
diisi dari `ctx` error. Jenis error yang belum ada di daftar memakai pesan asli.

Untuk menambah atau mengganti pesan dari proyek:
    from app.core.validation import MESSAGES
    MESSAGES["string_too_short"] = "Terlalu pendek, minimal {min_length} karakter"
"""

from typing import Any

from fastapi import Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

_INVALID_DATE = "Format tanggal tidak valid, gunakan YYYY-MM-DD"
_INVALID_DATETIME = "Format tanggal dan waktu tidak valid, gunakan format ISO 8601"
_INVALID_TIME = "Format waktu tidak valid, gunakan HH:MM:SS"
_INVALID_URL = "Harus berupa URL yang valid"

MESSAGES: dict[str, str] = {
    # Umum
    "missing": "Wajib diisi",
    "extra_forbidden": "Field ini tidak diizinkan",
    "frozen_field": "Field ini tidak boleh diubah",
    "none_required": "Harus kosong (null)",
    "json_invalid": "Format JSON tidak valid",
    "json_type": "Harus berupa JSON",
    "literal_error": "Harus salah satu dari: {expected}",
    "enum": "Harus salah satu dari: {expected}",
    # Teks
    "string_type": "Harus berupa teks",
    "string_too_short": "Minimal {min_length} karakter",
    "string_too_long": "Maksimal {max_length} karakter",
    "string_pattern_mismatch": "Format tidak sesuai",
    # Angka
    "int_type": "Harus berupa bilangan bulat",
    "int_parsing": "Harus berupa bilangan bulat",
    "int_from_float": "Harus berupa bilangan bulat",
    "float_type": "Harus berupa angka",
    "float_parsing": "Harus berupa angka",
    "decimal_type": "Harus berupa angka desimal",
    "decimal_parsing": "Harus berupa angka desimal",
    "decimal_max_digits": "Maksimal {max_digits} digit",
    "decimal_max_places": "Maksimal {decimal_places} angka di belakang koma",
    "decimal_whole_digits": "Maksimal {whole_digits} digit sebelum koma",
    "finite_number": "Harus berupa angka yang valid",
    "greater_than": "Harus lebih besar dari {gt}",
    "greater_than_equal": "Harus lebih besar dari atau sama dengan {ge}",
    "less_than": "Harus lebih kecil dari {lt}",
    "less_than_equal": "Harus lebih kecil dari atau sama dengan {le}",
    "multiple_of": "Harus kelipatan {multiple_of}",
    # Boolean
    "bool_type": "Harus berupa true atau false",
    "bool_parsing": "Harus berupa true atau false",
    # Koleksi
    "list_type": "Harus berupa daftar (list)",
    "tuple_type": "Harus berupa daftar (list)",
    "set_type": "Harus berupa daftar (list) tanpa duplikat",
    "dict_type": "Harus berupa objek",
    "model_type": "Harus berupa objek",
    "model_attributes_type": "Harus berupa objek",
    "too_short": "Minimal berisi {min_length} item",
    "too_long": "Maksimal berisi {max_length} item",
    # Tanggal dan waktu
    "date_type": _INVALID_DATE,
    "date_parsing": _INVALID_DATE,
    "date_from_datetime_parsing": _INVALID_DATE,
    "date_from_datetime_inexact": "Harus berupa tanggal tanpa jam",
    "date_past": "Harus tanggal di masa lalu",
    "date_future": "Harus tanggal di masa depan",
    "datetime_type": _INVALID_DATETIME,
    "datetime_parsing": _INVALID_DATETIME,
    "datetime_from_date_parsing": _INVALID_DATETIME,
    "datetime_object_invalid": _INVALID_DATETIME,
    "datetime_past": "Harus waktu di masa lalu",
    "datetime_future": "Harus waktu di masa depan",
    "time_type": _INVALID_TIME,
    "time_parsing": _INVALID_TIME,
    "timezone_aware": "Harus menyertakan zona waktu",
    "timezone_naive": "Tidak boleh menyertakan zona waktu",
    # Lainnya
    "uuid_type": "Harus berupa UUID yang valid",
    "uuid_parsing": "Harus berupa UUID yang valid",
    "uuid_version": "Versi UUID tidak sesuai",
    "url_type": _INVALID_URL,
    "url_parsing": _INVALID_URL,
    "url_syntax_violation": _INVALID_URL,
    "url_scheme": "Skema URL harus salah satu dari: {expected_schemes}",
    "url_too_long": "URL maksimal {max_length} karakter",
}


def _readable_ctx(ctx: dict[str, Any]) -> dict[str, Any]:
    # "'a', 'b' or 'c'" -> "'a', 'b' atau 'c'"
    return {k: v.replace(" or ", " atau ") if isinstance(v, str) else v for k, v in ctx.items()}


def translate(error: dict[str, Any]) -> str:
    """Kembalikan pesan Bahasa Indonesia untuk satu error Pydantic."""
    error_type = error.get("type", "")
    ctx = error.get("ctx") or {}
    original = error.get("msg", "")

    if error_type in ("value_error", "assertion_error"):
        # Validasi buatan sendiri: `raise ValueError("pesan")` -> pakai pesan itu apa adanya.
        if "error" in ctx:
            return str(ctx["error"])
        # Validasi email bawaan Pydantic (EmailStr)
        if original.startswith("value is not a valid email address"):
            return "Alamat email tidak valid"
        return original

    template = MESSAGES.get(error_type)
    if template is None:
        return original
    try:
        return template.format(**_readable_ctx(ctx))
    except (KeyError, IndexError):
        return original


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = [{**error, "msg": translate(error)} for error in exc.errors()]
    return JSONResponse(
        {"detail": jsonable_encoder(errors)},
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
    )
