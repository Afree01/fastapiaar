import importlib
from pathlib import Path
from string import Template

from .config import settings
from .naming import ModuleNames

# Nama package core dihitung saat runtime ("app.core" sekarang), supaya kode
# hasil generate tetap benar kalau core nanti dipindah menjadi package sendiri.
CORE_PACKAGE = __name__.rsplit(".", 1)[0]
TEMPLATES_DIR = Path(__file__).parent / "templates"

MODULE_FILES = ["models.py", "schemas.py", "repository.py", "service.py", "router.py"]


class GeneratorError(Exception):
    pass


def render(template: Path, **context: str) -> str:
    return Template(template.read_text(encoding="utf-8")).substitute(core=CORE_PACKAGE, **context)


def write(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8", newline="\n")


def modules_path() -> Path:
    package = importlib.import_module(settings.MODULES_PACKAGE)
    return Path(package.__path__[0])


def _auth_dependency() -> tuple[str, str] | None:
    """Baca MODULE_AUTH_DEPENDENCY ("paket.modul:nama") dan pastikan benar-benar ada."""
    value = settings.MODULE_AUTH_DEPENDENCY.strip()
    if not value:
        return None

    module_path, _, name = value.partition(":")
    if not module_path or not name.isidentifier():
        raise GeneratorError(
            f"MODULE_AUTH_DEPENDENCY tidak valid: {value!r}. Format: 'paket.modul:nama'"
        )
    try:
        found = hasattr(importlib.import_module(module_path), name)
    except ModuleNotFoundError:
        found = False
    if not found:
        raise GeneratorError(f"MODULE_AUTH_DEPENDENCY {value!r} tidak ditemukan")
    return module_path, name


def _router_context(names: ModuleNames, public: bool) -> dict[str, str]:
    auth = None if public else _auth_dependency()
    imports = {f"{CORE_PACKAGE}.pagination": "Page, PageParamsDep"}

    if auth is None:
        return {
            "fastapi_imports": "APIRouter, status",
            "project_imports": _import_lines(imports),
            "router": f'router = APIRouter(prefix="/{names.url}", tags=["{names.title}"])',
        }

    module_path, name = auth
    imports[module_path] = name
    return {
        "fastapi_imports": "APIRouter, Depends, status",
        "project_imports": _import_lines(imports),
        "router": (
            "# Semua endpoint di modul ini wajib login. Ganti dengan dependency lain\n"
            "# (mis. require_admin) atau hapus `dependencies` jika modul ini publik.\n"
            "router = APIRouter(\n"
            f'    prefix="/{names.url}",\n'
            f'    tags=["{names.title}"],\n'
            f"    dependencies=[Depends({name})],\n"
            ")"
        ),
    }


def _import_lines(imports: dict[str, str]) -> str:
    """Baris `from x import y` terurut, sesuai aturan pengurutan import (isort/ruff)."""
    return "\n".join(f"from {module} import {names}" for module, names in sorted(imports.items()))


def make_module(names: ModuleNames, public: bool = False) -> list[Path]:
    """Buat folder modul baru beserta file-filenya. Tidak pernah menimpa modul yang sudah ada.

    Secara default router-nya wajib login (MODULE_AUTH_DEPENDENCY); `public=True`
    membuat modul tanpa proteksi.
    """
    target = modules_path() / names.module
    if target.exists():
        raise GeneratorError(f"Modul '{names.module}' sudah ada di {target}")

    context = {
        "module": names.module,
        "class_name": names.class_name,
        "table": names.table,
        "url": names.url,
        "title": names.title,
        **_router_context(names, public),  # divalidasi sebelum folder dibuat
    }

    target.mkdir()
    created = [target / "__init__.py"]
    write(created[0], "")
    for filename in MODULE_FILES:
        path = target / filename
        write(path, render(TEMPLATES_DIR / "module" / f"{filename}.tpl", **context))
        created.append(path)

    importlib.invalidate_caches()
    return created
