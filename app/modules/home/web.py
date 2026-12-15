"""Halaman web modul home. Contoh pemakaian view; hapus modul ini jika tidak dipakai."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.core.config import settings
from app.core.views import view

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return view(request, "home/index.html", {"api_prefix": settings.API_PREFIX})
