import importlib
import pkgutil

from fastapi import APIRouter, FastAPI


def register_routers(app: FastAPI, package: str, prefix: str = "") -> list[str]:
    """Daftarkan otomatis setiap `<package>/<modul>/router.py` yang punya variabel `router`.

    Modul tanpa router.py dilewati. Error di dalam router.py tetap dimunculkan,
    supaya bug tidak tersembunyi.
    """
    pkg = importlib.import_module(package)
    loaded: list[str] = []

    for info in sorted(pkgutil.iter_modules(pkg.__path__), key=lambda m: m.name):
        if not info.ispkg:
            continue

        module_name = f"{package}.{info.name}.router"
        try:
            module = importlib.import_module(module_name)
        except ModuleNotFoundError as exc:
            if exc.name == module_name:
                continue
            raise

        router = getattr(module, "router", None)
        if isinstance(router, APIRouter):
            app.include_router(router, prefix=prefix)
            loaded.append(info.name)

    return loaded
