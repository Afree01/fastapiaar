"""Halaman reset password bawaan (tujuan tautan di email reset).

Tidak dipakai jika PASSWORD_RESET_URL diarahkan ke frontend sendiri.
"""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.core.config import settings
from app.core.views import view

router = APIRouter()


@router.get("/reset-password", response_class=HTMLResponse)
async def reset_password_page(request: Request):
    return view(
        request,
        "auth/reset_password.html",
        {"api_prefix": settings.API_PREFIX},
        # Token ada di URL: jangan sampai tersimpan di cache atau terkirim lewat Referer.
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
    )
