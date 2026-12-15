import sys
import textwrap

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from jinja2 import UndefinedError

from app.core import views
from app.core.discovery import register_routers, register_web_routers
from app.core.exceptions import NotFoundError, register_exception_handlers

HTML = {"accept": "text/html,application/xhtml+xml"}


def _write(path, content=""):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(content), encoding="utf-8")


@pytest.fixture
def project(tmp_path, monkeypatch):
    """Folder view global dan package modul palsu `viewmods` dengan template sendiri."""
    views_dir = tmp_path / "views"
    _write(views_dir / "layouts" / "base.html", "<main>{% block content %}{% endblock %}</main>")
    _write(views_dir / "hello.html", "Halo {{ name }}")
    _write(views_dir / "shop" / "override.html", "dari VIEWS_DIR")

    pkg = tmp_path / "viewmods"
    _write(pkg / "__init__.py")
    _write(pkg / "shop" / "__init__.py")
    _write(
        pkg / "shop" / "templates" / "page.html",
        '{% extends "layouts/base.html" %}{% block content %}Toko {{ app_name }}{% endblock %}',
    )
    _write(pkg / "shop" / "templates" / "override.html", "dari modul")
    _write(
        pkg / "shop" / "web.py",
        """
        from fastapi import APIRouter, Request
        router = APIRouter()

        @router.get("/shop")
        def page(request: Request):
            return {"web": True}
        """,
    )
    _write(
        pkg / "shop" / "router.py",
        """
        from fastapi import APIRouter
        router = APIRouter(prefix="/shop")

        @router.get("")
        def index():
            return {"api": True}
        """,
    )
    _write(pkg / "plain" / "__init__.py")  # modul tanpa templates/

    monkeypatch.syspath_prepend(str(tmp_path))
    yield views.create_templates(views_dir, "viewmods"), views_dir
    for name in [m for m in sys.modules if m == "viewmods" or m.startswith("viewmods.")]:
        del sys.modules[name]


def _render(templates, template_name, /, **context):
    return templates.env.get_template(template_name).render(**context)


# --- Lokasi template ----------------------------------------------------------


def test_template_from_views_dir(project):
    templates, _ = project
    assert _render(templates, "hello.html", name="Budi") == "Halo Budi"


def test_module_template_with_prefix_and_layout(project):
    templates, _ = project
    assert _render(templates, "shop/page.html") == "<main>Toko FastAPI AAR</main>"


def test_views_dir_overrides_module_template(project):
    templates, _ = project
    assert _render(templates, "shop/override.html") == "dari VIEWS_DIR"


def test_module_template_dirs_skips_modules_without_templates(project):
    assert set(views.module_template_dirs("viewmods")) == {"shop"}


def test_core_error_template_is_fallback(project):
    templates, _ = project
    html = _render(templates, "errors/default.html", status_code=404, message="Hilang")
    assert "404" in html and "Hilang" in html


# --- Keamanan dan ketelitian ----------------------------------------------------


def test_html_is_autoescaped(project):
    templates, _ = project
    html = _render(templates, "hello.html", name="<script>alert(1)</script>")
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_missing_variable_raises(project):
    templates, _ = project
    with pytest.raises(UndefinedError):
        _render(templates, "hello.html")


# --- Static ---------------------------------------------------------------------


def test_static_url_adds_version_for_existing_file():
    assert views.static_url("css/app.css").startswith("/static/css/app.css?v=")
    assert views.static_url("/tidak/ada.js") == "/static/tidak/ada.js"


def test_static_files_are_served(client):
    response = client.get("/static/css/app.css")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/css")


# --- Halaman bawaan ----------------------------------------------------------------


def test_home_page(client):
    response = client.get("/", headers=HTML)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "FastAPI AAR" in response.text
    assert "/static/css/app.css?v=" in response.text


def test_web_routes_are_hidden_from_openapi(client):
    assert "/" not in client.get("/openapi.json").json()["paths"]


# --- Registrasi route web ------------------------------------------------------------


def test_web_routes_registered_without_api_prefix(project):
    app = FastAPI()
    register_routers(app, "viewmods", prefix="/api")
    assert register_web_routers(app, "viewmods") == ["shop"]

    client = TestClient(app)
    assert client.get("/api/shop").json() == {"api": True}
    assert client.get("/shop").json() == {"web": True}
    paths = client.get("/openapi.json").json()["paths"]
    assert "/api/shop" in paths and "/shop" not in paths


# --- Halaman error ----------------------------------------------------------------------


def test_wants_html():
    def request(path, accept):
        return Request({"type": "http", "path": path, "headers": [(b"accept", accept.encode())]})

    assert views.wants_html(request("/docs/intro", "text/html"))
    assert not views.wants_html(request("/docs/intro", "application/json"))
    assert not views.wants_html(request("/api/users", "text/html"))
    assert not views.wants_html(request("/api", "text/html"))
    assert views.wants_html(request("/apiary", "text/html"))


def test_unknown_page_shows_html_404(client):
    response = client.get("/tidak-ada", headers=HTML)

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("text/html")
    assert "Halaman tidak ditemukan" in response.text


def test_api_errors_stay_json(client):
    assert client.get("/api/tidak-ada", headers=HTML).json() == {"detail": "Not Found"}
    assert client.get("/tidak-ada").json() == {"detail": "Not Found"}
    response = client.get("/api/users", headers=HTML)
    assert response.status_code == 401
    assert response.json() == {"detail": "Silakan login terlebih dahulu"}


@pytest.fixture
def error_app(project, monkeypatch):
    templates, views_dir = project
    monkeypatch.setattr(views, "get_templates", lambda: templates)

    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/artikel/{slug}")
    async def article(slug: str):
        raise NotFoundError("Artikel tidak ditemukan")

    return TestClient(app), views_dir


def test_app_error_on_web_page_renders_html(error_app):
    client, _ = error_app
    response = client.get("/artikel/x", headers=HTML)

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("text/html")
    assert "Artikel tidak ditemukan" in response.text


def test_custom_error_template_per_status(error_app):
    client, views_dir = error_app
    _write(views_dir / "errors" / "404.html", "Custom {{ status_code }}: {{ message }}")

    response = client.get("/artikel/x", headers=HTML)

    assert response.text == "Custom 404: Artikel tidak ditemukan"


def test_broken_error_template_falls_back_to_json(error_app):
    client, views_dir = error_app
    _write(views_dir / "errors" / "404.html", "{{ variabel_tidak_ada }}")

    response = client.get("/artikel/x", headers=HTML)

    assert response.status_code == 404
    assert response.json() == {"detail": "Artikel tidak ditemukan"}


def test_layout_main_class_block():
    env = views.get_templates().env
    default = env.from_string('{% extends "layouts/app.html" %}').render()
    custom = env.from_string(
        '{% extends "layouts/app.html" %}{% block main_class %}docs{% endblock %}'
    ).render()

    assert '<main class="container">' in default
    assert '<main class="docs">' in custom
