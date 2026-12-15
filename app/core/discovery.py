import importlib
import pkgutil
from collections.abc import Iterator
from types import ModuleType

from fastapi import APIRouter, FastAPI


def iter_module_files(package: str, filename: str) -> Iterator[tuple[str, ModuleType]]:
    """Import `<package>/<modul>/<filename>.py` untuk setiap modul yang memilikinya.

    Modul tanpa file tersebut dilewati. Error di dalam file tetap dimunculkan,
    supaya bug tidak tersembunyi.
    """
    pkg = importlib.import_module(package)

    for info in sorted(pkgutil.iter_modules(pkg.__path__), key=lambda m: m.name):
        if not info.ispkg:
            continue

        module_name = f"{package}.{info.name}.{filename}"
        try:
            module = importlib.import_module(module_name)
        except ModuleNotFoundError as exc:
            if exc.name == module_name:
                continue
            raise

        yield info.name, module


def register_routers(
    app: FastAPI,
    package: str,
    prefix: str = "",
    *,
    filename: str = "router",
    include_in_schema: bool = True,
) -> list[str]:
    """Daftarkan otomatis setiap `<package>/<modul>/<filename>.py` yang punya variabel `router`."""
    loaded: list[str] = []
    for name, module in iter_module_files(package, filename):
        router = getattr(module, "router", None)
        if isinstance(router, APIRouter):
            app.include_router(router, prefix=prefix, include_in_schema=include_in_schema)
            loaded.append(name)
    return loaded


def register_web_routers(app: FastAPI, package: str) -> list[str]:
    """Daftarkan setiap `<package>/<modul>/web.py`: halaman HTML, tanpa prefix API dan
    tanpa muncul di dokumentasi OpenAPI (/docs)."""
    return register_routers(app, package, filename="web", include_in_schema=False)


def import_models(package: str) -> list[str]:
    """Import setiap `<package>/<modul>/models.py` agar model terdaftar di Base.metadata."""
    return [name for name, _ in iter_module_files(package, "models")]
