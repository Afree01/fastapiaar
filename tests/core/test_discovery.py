import sys
import textwrap

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.discovery import register_routers


def _write(path, content=""):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(content), encoding="utf-8")


@pytest.fixture
def fake_modules(tmp_path, monkeypatch):
    """Package palsu `fakemods` dengan berbagai jenis modul."""
    pkg = tmp_path / "fakemods"
    _write(pkg / "__init__.py")

    # Modul normal dengan router
    _write(pkg / "alpha" / "__init__.py")
    _write(
        pkg / "alpha" / "router.py",
        """
        from fastapi import APIRouter
        router = APIRouter(prefix="/alpha")

        @router.get("")
        def index():
            return {"module": "alpha"}
        """,
    )

    # Modul tanpa router.py -> dilewati
    _write(pkg / "no_router" / "__init__.py")

    # router.py tanpa variabel `router` -> dilewati
    _write(pkg / "no_variable" / "__init__.py")
    _write(pkg / "no_variable" / "router.py", "x = 1\n")

    # File biasa (bukan package) -> dilewati
    _write(pkg / "helpers.py")

    monkeypatch.syspath_prepend(str(tmp_path))
    yield "fakemods"
    for name in [m for m in sys.modules if m == "fakemods" or m.startswith("fakemods.")]:
        del sys.modules[name]


def test_registers_only_valid_routers(fake_modules):
    app = FastAPI()

    loaded = register_routers(app, fake_modules, prefix="/api")

    assert loaded == ["alpha"]
    assert TestClient(app).get("/api/alpha").json() == {"module": "alpha"}


def test_error_inside_router_is_not_hidden(fake_modules, tmp_path):
    _write(tmp_path / "fakemods" / "broken" / "__init__.py")
    _write(tmp_path / "fakemods" / "broken" / "router.py", "import modul_yang_tidak_ada\n")

    with pytest.raises(ModuleNotFoundError, match="modul_yang_tidak_ada"):
        register_routers(FastAPI(), fake_modules)
