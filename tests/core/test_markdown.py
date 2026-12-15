import os
import textwrap

import pytest
from markupsafe import Markup

from app.core.exceptions import NotFoundError
from app.core.markdown import (
    Heading,
    MarkdownPage,
    PageGroup,
    adjacent_markdown_pages,
    group_markdown_pages,
    list_markdown_pages,
    load_markdown,
    load_markdown_page,
    parse_markdown,
    render_markdown,
)
from app.core.views import create_templates


def _write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(content).lstrip(), encoding="utf-8")


# --- Render ----------------------------------------------------------------------


def test_render_basic_markdown():
    html = render_markdown("Halo **dunia**")
    assert isinstance(html, Markup)
    assert html == "<p>Halo <strong>dunia</strong></p>\n"


def test_render_empty():
    assert render_markdown("") == "" and render_markdown(None) == ""


def test_tables_and_strikethrough():
    html = render_markdown("| a | b |\n|---|---|\n| 1 | 2 |\n\n~~lama~~")
    assert "<table>" in html and "<td>1</td>" in html
    assert "<s>lama</s>" in html


def test_code_block_keeps_language_class():
    html = render_markdown("```python\nprint('<x>')\n```")
    assert '<code class="language-python">' in html
    assert "&lt;x&gt;" in html


def test_raw_html_escaped_by_default():
    html = render_markdown('<script>alert(1)</script>\n\n<img src=x onerror="alert(1)">')
    assert "<script>" not in html and "<img" not in html
    assert "&lt;script&gt;" in html


def test_raw_html_allowed_when_opted_in():
    assert "<b>tebal</b>" in render_markdown("<b>tebal</b>", html=True)


def test_javascript_links_not_rendered():
    html = render_markdown("[klik](javascript:alert(1))")
    assert "href" not in html


# --- Dokumen: front matter, judul, daftar isi ---------------------------------------------


def test_front_matter_title_and_toc():
    doc = parse_markdown(
        textwrap.dedent(
            """\
            ---
            title: "Instalasi"
            order: 2
            ---
            # Judul di Isi

            ## Persiapan `venv`

            ### Langkah Pertama
            """
        )
    )
    assert doc.meta == {"title": "Instalasi", "order": "2"}
    assert doc.title == "Instalasi"
    assert doc.toc == [
        Heading(2, "Persiapan venv", "persiapan-venv"),
        Heading(3, "Langkah Pertama", "langkah-pertama"),
    ]
    assert '<h2 id="persiapan-venv">' in doc.html
    assert "order: 2" not in doc.html


def test_title_falls_back_to_first_h1():
    doc = parse_markdown("# Pertama\n\n# Kedua")
    assert doc.title == "Pertama"
    assert doc.meta == {}


# --- File dan halaman ----------------------------------------------------------------------


@pytest.fixture
def content(tmp_path):
    root = tmp_path / "docs"
    _write(root / "index.md", "# Beranda Dokumentasi\n")
    _write(root / "instalasi.md", "---\ntitle: Instalasi\norder: 1\n---\nIsi\n")
    _write(root / "konfigurasi.md", "---\norder: 2\n---\n# Konfigurasi\n")
    _write(root / "panduan" / "index.md", "# Panduan\n")
    _write(root / "panduan" / "queue.md", "# Queue\n")
    _write(root / "_draft.md", "# Draf\n")
    _write(tmp_path / "rahasia.md", "# Rahasia\n")
    _write(tmp_path / ".env", "SECRET_KEY=jangan-bocor\n")
    return root


def test_load_markdown_page(content):
    doc = load_markdown_page(content, "instalasi")
    assert doc.title == "Instalasi"
    assert "<p>Isi</p>" in doc.html


def test_load_markdown_page_folder_index_and_nested(content):
    assert load_markdown_page(content, "panduan").title == "Panduan"
    assert load_markdown_page(content, "panduan/queue").title == "Queue"


@pytest.mark.parametrize(
    "slug",
    ["tidak-ada", "../rahasia", "..", "panduan/../../rahasia", "/etc/passwd", ".env", "", "a//b"],
)
def test_load_markdown_page_rejects_missing_and_traversal(content, slug):
    with pytest.raises(NotFoundError, match="Halaman tidak ditemukan"):
        load_markdown_page(content, slug)


def test_load_markdown_reloads_after_file_changes(tmp_path):
    file = tmp_path / "a.md"
    file.write_text("# Satu", encoding="utf-8")
    assert load_markdown(file).title == "Satu"

    file.write_text("# Dua", encoding="utf-8")
    stat = file.stat()
    os.utime(file, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))

    assert load_markdown(file).title == "Dua"


def test_list_markdown_pages(content):
    pages = list_markdown_pages(content)

    assert [(p.slug, p.title) for p in pages] == [
        ("instalasi", "Instalasi"),
        ("konfigurasi", "Konfigurasi"),
        ("index", "Beranda Dokumentasi"),
        ("panduan", "Panduan"),
        ("panduan/queue", "Queue"),
    ]


def test_list_markdown_pages_missing_directory(tmp_path):
    assert list_markdown_pages(tmp_path / "tidak-ada") == []


# --- Filter template ---------------------------------------------------------------------


def test_markdown_template_filter(tmp_path):
    _write(tmp_path / "post.html", "<article>{{ body | markdown }}</article>")
    templates = create_templates(tmp_path)

    html = templates.env.get_template("post.html").render(body="**Hai** <i>x</i>")

    assert html == "<article><p><strong>Hai</strong> &lt;i&gt;x&lt;/i&gt;</p>\n</article>"


# --- Menu dan navigasi ----------------------------------------------------------------


def _page(slug, group=None):
    return MarkdownPage(slug=slug, title=slug.title(), meta={"group": group} if group else {})


PAGES = [
    _page("instalasi", "Memulai"),
    _page("konfigurasi", "Memulai"),
    _page("queue", "Fitur"),
    _page("lain"),
    _page("cli", "Memulai"),
]


def test_group_markdown_pages_keeps_order_and_merges_groups():
    groups = group_markdown_pages(PAGES)

    assert [g.name for g in groups] == ["Memulai", "Fitur", "Lainnya"]
    assert groups[0] == PageGroup("Memulai", [PAGES[0], PAGES[1], PAGES[4]])
    assert groups[2].pages == [PAGES[3]]


def test_group_markdown_pages_custom_key_and_default():
    pages = [MarkdownPage("a", "A", {"bagian": "X"}), MarkdownPage("b", "B", {})]
    groups = group_markdown_pages(pages, key="bagian", default="Umum")
    assert [g.name for g in groups] == ["X", "Umum"]


@pytest.mark.parametrize(
    ("slug", "expected"),
    [
        ("instalasi", (None, "konfigurasi")),
        ("queue", ("konfigurasi", "lain")),
        ("cli", ("lain", None)),
        ("tidak-ada", (None, None)),
    ],
)
def test_adjacent_markdown_pages(slug, expected):
    previous, following = adjacent_markdown_pages(PAGES, slug)
    assert (previous and previous.slug, following and following.slug) == expected


def test_navigation_from_real_files(content):
    pages = list_markdown_pages(content)
    assert [g.name for g in group_markdown_pages(pages)] == ["Lainnya"]
    previous, following = adjacent_markdown_pages(pages, "konfigurasi")
    assert previous.slug == "instalasi" and following.slug == "index"
