"""Markdown: render teks atau file `.md` menjadi HTML.

Di template:

    {{ artikel.isi | markdown }}

Untuk situs dokumentasi atau blog dari folder berisi file `.md`:

    from app.core.markdown import list_markdown_pages, load_markdown_page

    doc = load_markdown_page("content/docs", slug)   # NotFoundError jika tidak ada
    doc.title, doc.html, doc.toc, doc.meta

    pages = list_markdown_pages("content/docs")      # urut menurut `order`
    group_markdown_pages(pages)                      # menu per `group`
    adjacent_markdown_pages(pages, slug)             # (sebelumnya, berikutnya)

File boleh diawali front matter sederhana:

    ---
    title: Instalasi
    order: 1
    ---

Fitur: CommonMark, tabel, ~~coret~~, id otomatis di judul level 2-3 (untuk daftar isi).
HTML mentah di dalam Markdown di-escape kecuali `html=True`; pakai `html=True` hanya untuk
konten yang ditulis sendiri, jangan untuk input pengguna.
"""

import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from markdown_it import MarkdownIt
from markupsafe import Markup
from mdit_py_plugins.anchors import anchors_plugin
from mdit_py_plugins.front_matter import front_matter_plugin

from .exceptions import NotFoundError

_SLUG_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*(/[A-Za-z0-9][A-Za-z0-9_-]*)*")


@dataclass(frozen=True)
class Heading:
    level: int
    text: str
    id: str


@dataclass(frozen=True)
class MarkdownDocument:
    html: Markup
    title: str | None = None
    meta: dict[str, str] = field(default_factory=dict)
    toc: list[Heading] = field(default_factory=list)


@dataclass(frozen=True)
class MarkdownPage:
    slug: str
    title: str
    meta: dict[str, str]


@lru_cache
def _parser(html: bool) -> MarkdownIt:
    return (
        MarkdownIt("commonmark", {"html": html})
        .enable(["table", "strikethrough"])
        .use(front_matter_plugin)
        .use(anchors_plugin, min_level=2, max_level=3)
    )


def _parse_front_matter(raw: str) -> dict[str, str]:
    meta: dict[str, str] = {}
    for line in raw.splitlines():
        key, sep, value = line.partition(":")
        if sep and key.strip() and not key.startswith((" ", "#")):
            meta[key.strip()] = value.strip().strip("\"'")
    return meta


def parse_markdown(text: str, *, html: bool = False) -> MarkdownDocument:
    md = _parser(html)
    tokens = md.parse(text)

    meta: dict[str, str] = {}
    h1: str | None = None
    toc: list[Heading] = []
    for i, token in enumerate(tokens):
        if token.type == "front_matter":
            meta = _parse_front_matter(token.content)
        elif token.type == "heading_open":
            inline = tokens[i + 1]
            text_content = "".join(
                child.content
                for child in inline.children or []
                if child.type in ("text", "code_inline")
            )
            level = int(token.tag[1])
            if level == 1 and h1 is None:
                h1 = text_content
            heading_id = token.attrGet("id")
            if heading_id:
                toc.append(Heading(level, text_content, str(heading_id)))

    rendered = Markup(md.renderer.render(tokens, md.options, {}))
    return MarkdownDocument(html=rendered, title=meta.get("title") or h1, meta=meta, toc=toc)


def render_markdown(text: str | None, *, html: bool = False) -> Markup:
    """Markdown → HTML. Dipakai juga sebagai filter template `| markdown`."""
    if not text:
        return Markup("")
    return parse_markdown(text, html=html).html


@lru_cache(maxsize=256)
def _load_cached(path: str, mtime_ns: int, html: bool) -> MarkdownDocument:
    return parse_markdown(Path(path).read_text(encoding="utf-8"), html=html)


def load_markdown(path: str | Path, *, html: bool = False) -> MarkdownDocument:
    """Baca dan render file `.md`. Hasilnya di-cache sampai file berubah."""
    file = Path(path)
    return _load_cached(str(file.resolve()), file.stat().st_mtime_ns, html)


def _resolve_page(directory: str | Path, slug: str) -> Path | None:
    if not _SLUG_RE.fullmatch(slug):
        return None
    root = Path(directory).resolve()
    for candidate in (root / f"{slug}.md", root / slug / "index.md"):
        resolved = candidate.resolve()
        if resolved.is_relative_to(root) and resolved.is_file():
            return resolved
    return None


def load_markdown_page(
    directory: str | Path,
    slug: str,
    *,
    html: bool = False,
    not_found: str = "Halaman tidak ditemukan",
) -> MarkdownDocument:
    """Halaman `<directory>/<slug>.md` (atau `<slug>/index.md`) dari slug di URL.

    Slug hanya boleh berisi huruf, angka, `-`, `_`, dan `/`, sehingga URL seperti
    `../../.env` tidak bisa membaca file di luar `directory`. Melempar NotFoundError
    jika halaman tidak ada.
    """
    file = _resolve_page(directory, slug)
    if file is None:
        raise NotFoundError(not_found)
    return load_markdown(file, html=html)


def list_markdown_pages(directory: str | Path) -> list[MarkdownPage]:
    """Semua file `.md` di `directory` (termasuk subfolder), untuk menu navigasi.

    Diurutkan menurut `order` di front matter, lalu slug. File yang namanya diawali `_`
    dilewati.
    """
    root = Path(directory)
    if not root.is_dir():
        return []

    pages: list[MarkdownPage] = []
    for file in root.rglob("*.md"):
        relative = file.relative_to(root).with_suffix("").as_posix()
        if any(part.startswith("_") for part in relative.split("/")):
            continue
        slug = relative.removesuffix("/index") if relative != "index" else "index"
        doc = load_markdown(file)
        pages.append(MarkdownPage(slug=slug, title=doc.title or slug, meta=doc.meta))

    def sort_key(page: MarkdownPage) -> tuple[float, str]:
        try:
            order = float(page.meta.get("order", "inf"))
        except ValueError:
            order = float("inf")
        return order, page.slug

    return sorted(pages, key=sort_key)


@dataclass(frozen=True)
class PageGroup:
    name: str
    pages: list[MarkdownPage]


def group_markdown_pages(
    pages: list[MarkdownPage], *, key: str = "group", default: str = "Lainnya"
) -> list[PageGroup]:
    """Kelompokkan halaman menurut `key` di front matter (default `group`), untuk menu.

    Urutan grup mengikuti halaman pertamanya, dan urutan halaman tidak berubah, jadi atur
    urutan lewat `order`. Halaman dari grup yang sama tetap digabung meskipun tidak
    berurutan.
    """
    groups: dict[str, list[MarkdownPage]] = {}
    for page in pages:
        groups.setdefault(page.meta.get(key) or default, []).append(page)
    return [PageGroup(name, items) for name, items in groups.items()]


def adjacent_markdown_pages(
    pages: list[MarkdownPage], slug: str
) -> tuple[MarkdownPage | None, MarkdownPage | None]:
    """Halaman sebelum dan sesudah `slug`, untuk tombol Sebelumnya/Berikutnya."""
    slugs = [page.slug for page in pages]
    if slug not in slugs:
        return None, None
    i = slugs.index(slug)
    previous = pages[i - 1] if i > 0 else None
    following = pages[i + 1] if i + 1 < len(pages) else None
    return previous, following
