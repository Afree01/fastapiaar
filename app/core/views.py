"""View: halaman HTML dengan template Jinja2.

    from app.core.views import view

    @router.get("/")
    async def home(request: Request):
        return view(request, "home/index.html", {"title": "Beranda"})

Template dicari berurutan di:

1. `VIEWS_DIR` (default `app/templates/views/`), untuk layout dan halaman umum;
2. folder `templates/` milik modul, dipanggil dengan awalan nama modul:
   `app/modules/docs/templates/page.html` → `"docs/page.html"`;
3. template bawaan framework (halaman error).

Urutan ini membuat template modul bisa ditimpa dari `VIEWS_DIR` tanpa mengubah modulnya.
"""

import importlib
import logging
import pkgutil
from functools import lru_cache
from http import HTTPStatus
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from jinja2 import (
    BaseLoader,
    ChoiceLoader,
    Environment,
    FileSystemLoader,
    PrefixLoader,
    StrictUndefined,
    select_autoescape,
)

from .config import settings

logger = logging.getLogger(__name__)

CORE_VIEWS_DIR = Path(__file__).parent / "templates" / "views"


def module_template_dirs(package: str) -> dict[str, Path]:
    """Folder `templates/` setiap modul di `package`, dengan nama modul sebagai kunci."""
    pkg = importlib.import_module(package)
    dirs: dict[str, Path] = {}
    for info in sorted(pkgutil.iter_modules(pkg.__path__), key=lambda m: m.name):
        if not info.ispkg:
            continue
        for base in pkg.__path__:
            candidate = Path(base) / info.name / "templates"
            if candidate.is_dir():
                dirs[info.name] = candidate
                break
    return dirs


def static_url(path: str) -> str:
    """URL file statis, dengan `?v=<waktu ubah>` agar browser tidak memakai versi lama."""
    path = path.lstrip("/")
    url = f"{settings.STATIC_URL.rstrip('/')}/{path}"
    file = Path(settings.STATIC_DIR) / path
    if file.is_file():
        url += f"?v={int(file.stat().st_mtime)}"
    return url


def create_templates(views_dir: str | Path, modules_package: str | None = None) -> Jinja2Templates:
    loaders: list[BaseLoader] = [FileSystemLoader(views_dir)]
    if modules_package:
        module_dirs = module_template_dirs(modules_package)
        if module_dirs:
            loaders.append(
                PrefixLoader({name: FileSystemLoader(path) for name, path in module_dirs.items()})
            )
    loaders.append(FileSystemLoader(CORE_VIEWS_DIR))

    env = Environment(
        loader=ChoiceLoader(loaders),
        autoescape=select_autoescape(["html", "htm", "xml"]),
        undefined=StrictUndefined,  # variabel yang lupa dikirim langsung ketahuan
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.globals.update(
        app_name=settings.APP_NAME,
        app_env=settings.APP_ENV,
        static=static_url,
    )
    # Di-import di sini karena markdown -> exceptions -> views (hindari import melingkar).
    from .markdown import render_markdown

    env.filters["markdown"] = render_markdown
    return Jinja2Templates(env=env)


@lru_cache
def get_templates() -> Jinja2Templates:
    return create_templates(settings.VIEWS_DIR, settings.MODULES_PACKAGE)


def view(
    request: Request,
    name: str,
    context: dict[str, Any] | None = None,
    *,
    status_code: int = 200,
    headers: dict[str, str] | None = None,
) -> HTMLResponse:
    """Render template `name` menjadi response HTML."""
    return get_templates().TemplateResponse(
        request, name, context or {}, status_code=status_code, headers=headers
    )


def wants_html(request: Request) -> bool:
    """True jika request datang dari browser ke halaman web (bukan ke API)."""
    if "text/html" not in request.headers.get("accept", ""):
        return False
    prefix = settings.API_PREFIX.rstrip("/")
    path = request.url.path
    return not (prefix and (path == prefix or path.startswith(prefix + "/")))


def render_error(
    request: Request,
    status_code: int,
    message: str,
    headers: dict[str, str] | None = None,
) -> HTMLResponse | None:
    """Halaman error HTML: `errors/<kode>.html`, atau `errors/default.html` jika tidak ada.

    Mengembalikan None jika template error sendiri gagal dirender, supaya pemanggil
    bisa jatuh kembali ke response JSON.
    """
    try:
        status = HTTPStatus(status_code)
        title = status.phrase
    except ValueError:
        title = "Error"
    context = {"status_code": status_code, "title": title, "message": message}
    try:
        template = get_templates().env.select_template(
            [f"errors/{status_code}.html", "errors/default.html"]
        )
        html = template.render(request=request, **context)
    except Exception:
        logger.exception("Gagal merender halaman error %s", status_code)
        return None
    return HTMLResponse(html, status_code=status_code, headers=headers)


def register_views(app: FastAPI) -> None:
    """Sajikan `STATIC_DIR` di `STATIC_URL` (jika foldernya ada)."""
    if Path(settings.STATIC_DIR).is_dir():
        app.mount(
            settings.STATIC_URL.rstrip("/"),
            StaticFiles(directory=settings.STATIC_DIR),
            name="static",
        )


__all__ = [
    "create_templates",
    "get_templates",
    "register_views",
    "render_error",
    "static_url",
    "view",
    "wants_html",
]
