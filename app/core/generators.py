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


def make_module(names: ModuleNames) -> list[Path]:
    """Buat folder modul baru beserta file-filenya. Tidak pernah menimpa modul yang sudah ada."""
    target = modules_path() / names.module
    if target.exists():
        raise GeneratorError(f"Modul '{names.module}' sudah ada di {target}")

    context = {
        "module": names.module,
        "class_name": names.class_name,
        "table": names.table,
        "url": names.url,
        "title": names.title,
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
