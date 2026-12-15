# FastAPI AAR

[![CI](https://github.com/Afree01/fastapiaar/actions/workflows/ci.yml/badge.svg)](https://github.com/Afree01/fastapiaar/actions/workflows/ci.yml)

Kerangka proyek ringan bergaya Laravel/Django di atas [FastAPI](https://fastapi.tiangolo.com).
FastAPI tetap dipakai apa adanya; yang ditambahkan adalah struktur, konvensi, CLI, dan
base class supaya fitur baru bisa dibuat cepat dan seragam.

**Fitur:** struktur modular per fitur · auto-discovery router, model, dan perintah CLI ·
CLI `manage.py` (generator modul, migration, server) · CRUD generik dengan pagination ·
error dan pesan validasi berbahasa Indonesia · autentikasi JWT dengan refresh token dan role ·
rate limiting · CORS · halaman web (template Jinja2 dan file statis) · mail · queue · cache ·
alat bantu test (fixture, factory, fake).

## Daftar isi

- [Kebutuhan](#kebutuhan)
- [Instalasi](#instalasi)
- [Struktur proyek](#struktur-proyek)
- [Perintah CLI](#perintah-cli)
- [Membuat fitur baru](#membuat-fitur-baru)
- [Konfigurasi (.env)](#konfigurasi-env)
- [Autentikasi](#autentikasi)
- [Format response](#format-response)
- [Rate limiting](#rate-limiting)
- [Halaman web (view)](#halaman-web-view)
- [Mail](#mail)
- [Queue](#queue)
- [Cache](#cache)
- [Testing dan kualitas kode](#testing-dan-kualitas-kode)
- [Menjalankan di production](#menjalankan-di-production)
- [Aturan arsitektur](#aturan-arsitektur)

## Kebutuhan

- Python 3.12 atau lebih baru
- Database: SQLite (default, tanpa instalasi). PostgreSQL/MySQL juga bisa, lihat
  [Konfigurasi](#konfigurasi-env).

## Instalasi

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"

copy .env.example .env                # Linux/macOS: cp .env.example .env
python manage.py key:generate         # isi SECRET_KEY di .env
python manage.py migrate              # buat tabel
python manage.py user:create --admin  # buat akun admin pertama
python manage.py serve
```

Buka dokumentasi API interaktif di <http://127.0.0.1:8000/docs>.

## Struktur proyek

```
├── manage.py               # pintu masuk CLI
├── migrations/             # file migration database (Alembic)
├── app/
│   ├── main.py             # create_app(): merakit aplikasi
│   ├── core/               # ← framework: jangan taruh logika aplikasi di sini
│   │   ├── config.py       # Settings dari .env
│   │   ├── database.py     # engine, Base, DBSession
│   │   ├── repository.py   # BaseRepository (CRUD generik)
│   │   ├── service.py      # BaseService (CRUD generik + commit)
│   │   ├── pagination.py   # Page, PageParamsDep
│   │   ├── exceptions.py   # NotFoundError, ConflictError, ... + handler
│   │   ├── validation.py   # terjemahan pesan validasi
│   │   ├── security.py     # hash password, JWT, BearerToken
│   │   ├── rate_limit.py   # rate_limit("5/minute")
│   │   ├── views.py        # view(request, "halaman.html"), halaman error
│   │   ├── mail.py         # mail.send(Message(...))
│   │   ├── queue.py        # @task, dispatch, worker
│   │   ├── cache.py        # cache.get/set/remember
│   │   ├── factory.py      # Factory untuk data contoh
│   │   ├── testing.py      # plugin pytest: fixture, acting_as
│   │   ├── cli.py          # perintah manage.py
│   │   └── templates/      # template untuk make:module dan halaman error bawaan
│   ├── templates/
│   │   ├── views/          # layout dan halaman HTML (Jinja2)
│   │   └── mail/           # template email (Jinja2)
│   ├── static/             # CSS, JS, gambar → /static/...
│   └── modules/            # ← aplikasi: satu folder per fitur
│       ├── auth/           # login, register, refresh, logout, me
│       ├── user/           # model User, manajemen user (admin), email selamat datang
│       ├── home/           # halaman beranda / (contoh view)
│       └── health/         # GET /api/health
└── tests/
```

Setiap modul berisi file-file berikut, semuanya opsional:

| File | Isi |
|---|---|
| `router.py` | endpoint API (di bawah `/api`); hanya menerima request dan memanggil service |
| `web.py` | halaman HTML (tanpa prefix `/api`, tidak tampil di `/docs`) |
| `templates/` | template halaman milik modul, dipanggil sebagai `<modul>/<file>.html` |
| `schemas.py` | schema Pydantic untuk input dan output |
| `models.py` | model tabel (SQLAlchemy) |
| `service.py` | logika bisnis dan transaksi (commit) |
| `repository.py` | query database |
| `tasks.py` | task untuk queue |
| `factories.py` | factory data contoh untuk test |
| `commands.py` | perintah CLI tambahan untuk modul ini |

Router, halaman web, model, task, dan perintah CLI di setiap modul **terdaftar otomatis**; tidak perlu
mengedit `main.py`.

## Perintah CLI

Jalankan dengan `python manage.py <perintah>`. Tambahkan `--help` untuk detail.

| Perintah | Fungsi |
|---|---|
| `serve [--port 8000] [--reload/--no-reload]` | jalankan server (auto-reload mengikuti `APP_DEBUG`) |
| `make:module <nama> [--plural <jamak>] [--public]` | buat modul baru dengan CRUD lengkap (default wajib login) |
| `make:migration "<deskripsi>" [--empty]` | buat migration dari perubahan model |
| `migrate` | jalankan migration yang belum dijalankan |
| `migrate:rollback [--step N]` | batalkan migration terakhir |
| `migrate:status` | status setiap migration |
| `key:generate [--force] [--show]` | buat `SECRET_KEY` di `.env` |
| `user:create [--admin]` | buat user (password diminta tanpa ditampilkan) |
| `auth:prune-tokens` | hapus refresh token kedaluwarsa/dicabut dan token reset password kedaluwarsa (cocok dijadwalkan harian) |
| `mail:test <email>` | kirim email percobaan untuk mengecek konfigurasi mail |
| `queue:work [--queue a,b] [--stop-when-empty] [--max-jobs N]` | jalankan worker queue |
| `queue:failed` | daftar job yang gagal |
| `queue:retry <id\|all>` | masukkan kembali job gagal ke antrean |
| `queue:flush` | hapus semua catatan job gagal |
| `cache:clear` | kosongkan cache |
| `cache:prune` | hapus entri cache database yang kedaluwarsa |

## Membuat fitur baru

Contoh membuat fitur produk:

```powershell
python manage.py make:module product
```

Perintah ini membuat `app/modules/product/` dengan endpoint:

| Method | URL | Fungsi |
|---|---|---|
| GET | `/api/products?page=1&per_page=15` | daftar (paginated) |
| GET | `/api/products/{id}` | detail |
| POST | `/api/products` | tambah |
| PATCH | `/api/products/{id}` | ubah sebagian |
| DELETE | `/api/products/{id}` | hapus |

**Semua endpoint modul baru wajib login secara default** (aman secara default: lupa
membuka akses lebih mudah ketahuan daripada lupa menutupnya). Di `router.py` hasil generate:

```python
router = APIRouter(
    prefix="/products",
    tags=["Products"],
    dependencies=[Depends(require_login)],
)
```

- Khusus admin: ganti `require_login` dengan `require_admin`.
- Modul publik: buat dengan `make:module product --public`, atau hapus baris `dependencies`.
- Campuran (mis. daftar publik, tambah/ubah wajib login): buat dengan `--public`, lalu pasang
  `CurrentUser`/`AdminUser` di endpoint yang perlu dilindungi (lihat [Autentikasi](#autentikasi)).

Lalu:

1. Tambahkan kolom di `models.py`:
   ```python
   class Product(TimestampMixin, Base):
       __tablename__ = "products"

       id: Mapped[int] = mapped_column(primary_key=True)
       name: Mapped[str] = mapped_column(String(255))
       price: Mapped[int]
   ```
2. Tambahkan field di `schemas.py` (`ProductBase` untuk field bersama, `ProductUpdate` dengan
   semua field opsional):
   ```python
   class ProductBase(BaseModel):
       name: str = Field(min_length=1, max_length=255)
       price: int = Field(ge=0)


   class ProductUpdate(BaseModel):
       name: str | None = Field(default=None, min_length=1, max_length=255)
       price: int | None = Field(default=None, ge=0)
   ```
3. Buat dan jalankan migration:
   ```powershell
   python manage.py make:migration "create products table"
   python manage.py migrate
   ```

### Konvensi penamaan

Nama modul memakai **bahasa Inggris, bentuk tunggal**. Bentuk lain dibuat otomatis:

| Input | Modul | Class | Tabel | URL |
|---|---|---|---|---|
| `product` | `product` | `Product` | `products` | `/products` |
| `OrderItem` / `order-item` | `order_item` | `OrderItem` | `order_items` | `/order-items` |
| `category` | `category` | `Category` | `categories` | `/categories` |

Jika bentuk jamaknya keliru, tentukan sendiri: `make:module cactus --plural cacti`.

### Menambah logika bisnis

Override method di service, lalu panggil versi aslinya:

```python
class ProductService(BaseService[Product]):
    repository_class = ProductRepository

    async def create(self, data: ProductCreate) -> Product:
        if data.price > 1_000_000_000:
            raise BadRequestError("Harga terlalu besar")
        return await super().create(data)
```

Query khusus ditaruh di repository:

```python
class ProductRepository(BaseRepository[Product]):
    model = Product
    label = "Produk"  # dipakai di pesan "Produk tidak ditemukan"

    async def cheapest(self, limit: int = 5) -> list[Product]:
        stmt = select(Product).order_by(Product.price).limit(limit)
        return list(await self.db.scalars(stmt))
```

### Menambah perintah CLI dari modul

Buat `app/modules/<modul>/commands.py`:

```python
import typer


def register(cli: typer.Typer) -> None:
    @cli.command("product:import")
    def import_products(path: str):
        """Impor produk dari file CSV."""
        ...
```

## Konfigurasi (.env)

| Variabel | Default | Keterangan |
|---|---|---|
| `APP_NAME` | `FastAPI AAR` | judul di dokumentasi API |
| `APP_ENV` | `local` | `local`, `testing`, `production`, ... |
| `APP_DEBUG` | `true` | **wajib `false` di production**: menyembunyikan detail error |
| `API_PREFIX` | `/api` | awalan semua endpoint modul |
| `SECRET_KEY` | *(kosong)* | **wajib**, min. 32 karakter; buat dengan `key:generate` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | masa berlaku access token |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `30` | masa berlaku sesi login |
| `APP_URL` | `http://127.0.0.1:8000` | alamat publik aplikasi, untuk tautan di email |
| `PASSWORD_RESET_URL` | *(kosong = halaman bawaan)* | tautan di email reset; wajib memuat `{token}` |
| `PASSWORD_RESET_EXPIRE_MINUTES` | `60` | masa berlaku tautan reset |
| `PASSWORD_RESET_THROTTLE_SECONDS` | `60` | jeda minimal antar email reset untuk akun yang sama |
| `RATE_LIMIT_ENABLED` | `true` | aktif/nonaktifkan rate limiting |
| `AUTH_RATE_LIMIT` | `5/minute` | batas login dan register per IP |
| `CORS_ORIGINS` | *(kosong)* | origin frontend, pisahkan dengan koma |
| `CORS_ALLOW_CREDENTIALS` | `false` | hanya perlu `true` jika memakai cookie |
| `PAGINATION_PER_PAGE` | `15` | jumlah data per halaman default |
| `PAGINATION_MAX_PER_PAGE` | `100` | batas maksimum `per_page` |
| `DATABASE_URL` | SQLite `./database.db` | lihat contoh di `.env.example` |
| `DB_ECHO` | `false` | tampilkan query SQL di log |
| `MODULE_AUTH_DEPENDENCY` | `app.modules.auth.dependencies:require_login` | proteksi yang dipasang `make:module`; kosongkan agar modul baru publik |
| `VIEWS_DIR` | `app/templates/views` | folder layout dan halaman HTML |
| `STATIC_DIR` / `STATIC_URL` | `app/static` / `/static` | folder file statis dan URL-nya |
| `MAIL_DRIVER` | `log` | `log` (tampil di console) atau `smtp` |
| `MAIL_HOST` / `MAIL_PORT` | `localhost` / `587` | server SMTP |
| `MAIL_USERNAME` / `MAIL_PASSWORD` | *(kosong)* | login SMTP |
| `MAIL_ENCRYPTION` | `starttls` | `starttls` (port 587), `ssl` (port 465), atau `none` |
| `MAIL_FROM_ADDRESS` / `MAIL_FROM_NAME` | `noreply@example.com` / `APP_NAME` | pengirim |
| `MAIL_TEMPLATES_DIR` | `app/templates/mail` | folder template email |
| `QUEUE_DRIVER` | `sync` | `sync` (langsung jalan) atau `database` (butuh worker) |
| `QUEUE_RETRY_AFTER` | `90` | detik sebelum job yang macet diambil ulang |
| `CACHE_DRIVER` | `memory` | `memory` atau `database` |
| `CACHE_TTL` | `3600` | masa simpan default (detik) |
| `CACHE_PREFIX` | *(kosong)* | awalan key, berguna jika beberapa aplikasi berbagi database |

Untuk PostgreSQL atau MySQL, pasang driver async-nya (`pip install asyncpg` atau
`pip install aiomysql`) lalu ganti `DATABASE_URL`.

## Autentikasi

Alur untuk client/frontend:

1. `POST /api/auth/login` dengan `{"email", "password"}` → `access_token` (30 menit)
   dan `refresh_token` (30 hari).
2. Kirim header `Authorization: Bearer <access_token>` di setiap request.
3. Saat mendapat 401 karena token kedaluwarsa, panggil `POST /api/auth/refresh` dengan
   `{"refresh_token"}` → pasangan token **baru**. Refresh token lama langsung tidak berlaku.
4. Logout: `POST /api/auth/logout` dengan `{"refresh_token"}`.

Mencoba di `/docs`: login, salin `access_token`, klik **Authorize**, tempel token-nya.

### Lupa password

1. `POST /api/auth/forgot-password` dengan `{"email"}` → selalu **202** dengan pesan yang sama,
   baik email terdaftar maupun tidak. Jika akunnya ada dan aktif, email berisi tautan dikirim.
2. Tautan membuka halaman bawaan `/reset-password?token=...`. Pengguna mengisi password baru,
   dan halaman itu memanggil `POST /api/auth/reset-password` dengan `{"token", "password"}`.
3. Setelah berhasil, **semua sesi login user itu dicabut**; login lagi dengan password baru.

Punya frontend sendiri? Arahkan tautan di email ke sana, lalu panggil endpoint di langkah 2:

```ini
PASSWORD_RESET_URL=https://app.example.com/reset-password?token={token}
```

Pastikan `APP_URL` berisi alamat publik aplikasi (dipakai untuk tautan halaman bawaan).

### Ganti password

`POST /api/auth/change-password` (wajib login) dengan `{"current_password", "password"}`:

- Password lama wajib benar (400 `Password saat ini salah` jika keliru), dan password baru
  harus berbeda.
- Response berisi pasangan token **baru**: perangkat ini tetap login, simpan token barunya.
  Semua perangkat lain dikeluarkan.
- Pemilik akun menerima email pemberitahuan. Email yang sama juga dikirim setelah reset lewat
  lupa password.
- Access token perangkat lain yang sudah terlanjur dikeluarkan tetap berlaku sampai
  kedaluwarsa (paling lama `ACCESS_TOKEN_EXPIRE_MINUTES`), karena access token tidak dicek ke
  database. Refresh token-nya langsung tidak berlaku.

### Melindungi endpoint

Di FastAPI, peran "route middleware" Laravel (`auth:sanctum`) dijalankan oleh **dependency**,
bukan middleware. Dependency bisa memberikan objek `user` ke endpoint dan otomatis tampil
(ikon gembok) di `/docs`:

```python
from app.modules.auth.dependencies import (
    AdminUser,
    CurrentUser,
    require_admin,
    require_login,
    require_role,
)

router = APIRouter(dependencies=[Depends(require_login)])  # seluruh router wajib login
router = APIRouter(dependencies=[Depends(require_admin)])  # seluruh router khusus admin


@router.get("/orders")
async def my_orders(user: CurrentUser): ...  # wajib login


@router.delete("/{id}")
async def destroy(id: int, admin: AdminUser): ...  # wajib admin
```

Catatan keamanan:

- Password disimpan dengan hash Argon2; refresh token disimpan sebagai hash SHA-256.
- Login gagal selalu menjawab "Email atau password salah" dengan waktu respons yang sama,
  sehingga tidak bisa dipakai untuk menebak email terdaftar.
- Jika refresh token yang sudah dipakai dipakai lagi (tanda dicuri), semua sesi user itu dicabut.
  Sesi yang diakhiri karena ganti/reset password dihapus, sehingga perangkat lama yang mencoba
  refresh hanya ditolak dan tidak ikut mengeluarkan sesi baru.
- Registrasi publik selalu menghasilkan role `user`. Admin dibuat lewat `user:create --admin`
  atau oleh admin lain di `/api/users`.
- Mengganti `SECRET_KEY` membuat semua access token tidak berlaku.
- Token reset password: acak, disimpan sebagai hash, **sekali pakai**, berlaku
  `PASSWORD_RESET_EXPIRE_MINUTES` (60 menit), dan hanya tautan terbaru yang berlaku. Permintaan
  berulang untuk akun yang sama dalam `PASSWORD_RESET_THROTTLE_SECONDS` (60 detik) tidak
  mengirim email baru, supaya fitur ini tidak bisa dipakai membanjiri kotak masuk orang lain.
- Halaman reset menghapus token dari address bar dan dikirim dengan `Cache-Control: no-store`,
  `Referrer-Policy: no-referrer`.
- Dengan `QUEUE_DRIVER=database`, tautan reset ikut tersimpan di tabel `jobs` sampai email
  terkirim; jaga akses ke database seperti menjaga data sensitif lainnya.

## Format response

Mengikuti gaya bawaan FastAPI:

```jsonc
// Data tunggal: dikembalikan apa adanya
{"id": 1, "name": "Kopi", "created_at": "2026-12-15T06:40:13Z", ...}

// Daftar dengan pagination
{"data": [...], "meta": {"page": 1, "per_page": 15, "total": 42, "last_page": 3}}

// Error
{"detail": "Product tidak ditemukan"}

// Error validasi (422): struktur bawaan FastAPI, pesan berbahasa Indonesia
{"detail": [{"type": "missing", "loc": ["body", "name"], "msg": "Wajib diisi", ...}]}
```

Waktu selalu dalam UTC (akhiran `Z`); konversi ke zona waktu lokal dilakukan di client.

Lempar exception dari service/repository, bukan `HTTPException`:

| Exception | Status | Pesan default |
|---|---|---|
| `BadRequestError` | 400 | Permintaan tidak valid |
| `UnauthorizedError` | 401 | Silakan login terlebih dahulu |
| `ForbiddenError` | 403 | Anda tidak memiliki akses |
| `NotFoundError` | 404 | Data tidak ditemukan |
| `ConflictError` | 409 | Data bertentangan dengan data yang sudah ada |
| `TooManyRequestsError` | 429 | Terlalu banyak percobaan, coba lagi nanti |

Pelanggaran UNIQUE/FOREIGN KEY otomatis menjadi 409. Error tak terduga menjadi 500
"Terjadi kesalahan pada server" (detail hanya tampil saat `APP_DEBUG=true`).

Pesan validasi bisa diubah dari proyek:

```python
from app.core.validation import MESSAGES

MESSAGES["missing"] = "Field ini harus diisi"
```

## Rate limiting

Login dan register dibatasi `AUTH_RATE_LIMIT` per IP. Untuk endpoint lain:

```python
from app.core.rate_limit import rate_limit

@router.post("/contact", dependencies=[Depends(rate_limit("3/hour"))])
```

Jika batas terlampaui: status 429 dengan header `Retry-After` (detik).

**Batasan:** hitungan disimpan di memori proses. Dengan beberapa worker
(`--workers 4`), setiap worker menghitung sendiri-sendiri, dan hitungan hilang saat server
restart. Untuk skala besar, ganti dengan penyimpanan bersama seperti Redis.

## Halaman web (view)

Selain API JSON, modul bisa punya halaman HTML. Taruh route-nya di `web.py` (bukan
`router.py`) dan template-nya di folder `templates/` milik modul:

```
app/modules/docs/
├── web.py
└── templates/
    ├── index.html
    └── page.html
```

```python
# app/modules/docs/web.py
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.core.exceptions import NotFoundError
from app.core.views import view

router = APIRouter(prefix="/docs-site")
PAGES = {"instalasi": "Instalasi", "konfigurasi": "Konfigurasi"}


@router.get("", response_class=HTMLResponse)
async def index(request: Request):
    return view(request, "docs/index.html", {"pages": PAGES})


@router.get("/{slug}", response_class=HTMLResponse)
async def page(request: Request, slug: str):
    if slug not in PAGES:
        raise NotFoundError("Halaman dokumentasi tidak ditemukan")
    return view(request, "docs/page.html", {"title": PAGES[slug]})
```

```jinja
{# app/modules/docs/templates/page.html #}
{% extends "layouts/app.html" %}

{% block title %}{{ title }} · {{ app_name }}{% endblock %}

{% block content %}
<h1>{{ title }}</h1>
{% endblock %}
```

- Route di `web.py` **tidak** memakai prefix `/api` dan tidak tampil di dokumentasi API
  (`/docs`). Hati-hati memakai prefix `/docs`, karena URL itu sudah dipakai FastAPI.
- Template dicari di `app/templates/views/` dulu, lalu di `templates/` milik modul
  (`docs/page.html` → `app/modules/docs/templates/page.html`). Jadi template modul bisa
  ditimpa tanpa mengubah modulnya.
- Layout dasar ada di `app/templates/views/layouts/app.html`, dengan block `title`, `head`,
  `nav`, `main_class`, `content`, `footer`, dan `scripts`. `main_class` (default
  `container`, lebar maksimal 960px) bisa diganti untuk halaman yang butuh tata letak lain,
  misalnya `{% block main_class %}docs{% endblock %}`.
- Di setiap template tersedia `app_name`, `app_env`, `request`, `url_for()`, dan
  `static("css/app.css")`. `static()` menambahkan `?v=...` sehingga browser otomatis memuat
  versi terbaru setelah file berubah.
- File di `app/static/` bisa diakses di `/static/...`.
- Isi `{{ ... }}` di-escape otomatis (aman dari XSS). Variabel yang lupa dikirim langsung
  menimbulkan error; untuk variabel opsional pakai `{% if x is defined %}`.
- **Halaman error:** browser yang membuka halaman web yang tidak ada (atau memicu
  `NotFoundError` dan sejenisnya) mendapat halaman HTML, bukan JSON. Buat
  `app/templates/views/errors/404.html` (atau `errors/default.html` untuk semua kode) untuk
  mengganti tampilannya; variabel yang tersedia: `status_code`, `title`, `message`. Request
  ke `/api/...` tetap mendapat JSON.
- **Belum tersedia:** login berbasis cookie/session dan proteksi CSRF untuk form. Halaman web
  saat ini cocok untuk konten publik (dokumentasi, landing page, blog). Form yang mengubah
  data sebaiknya tetap lewat API.

Modul `home` (halaman `/`) adalah contoh; hapus atau ubah sesuai kebutuhan.

### Markdown

Untuk teks di template: `{{ artikel.isi | markdown }}`.

Untuk situs dokumentasi atau blog, tulis kontennya sebagai file `.md`:

```
content/docs/
├── instalasi.md        → /panduan/instalasi
├── konfigurasi.md      → /panduan/konfigurasi
└── fitur/
    ├── index.md        → /panduan/fitur
    └── queue.md        → /panduan/fitur/queue
```

```markdown
---
title: Instalasi
group: Memulai
order: 1
---

## Kebutuhan

Python 3.12 atau lebih baru.
```

```python
# app/modules/guide/web.py
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.core.markdown import (
    adjacent_markdown_pages,
    group_markdown_pages,
    list_markdown_pages,
    load_markdown_page,
)
from app.core.views import view

router = APIRouter(prefix="/panduan")
CONTENT = "content/docs"


@router.get("/{slug:path}", response_class=HTMLResponse)
async def page(request: Request, slug: str):
    doc = load_markdown_page(CONTENT, slug)  # halaman tidak ada → 404 HTML
    pages = list_markdown_pages(CONTENT)
    previous, following = adjacent_markdown_pages(pages, slug)
    return view(
        request,
        "guide/page.html",
        {
            "doc": doc,
            "groups": group_markdown_pages(pages),  # menu per `group`
            "previous": previous,
            "next": following,
        },
    )
```

```jinja
{# app/modules/guide/templates/page.html #}
{% extends "layouts/app.html" %}

{% block title %}{{ doc.title }} · {{ app_name }}{% endblock %}

{% block content %}
<nav>
  {% for group in groups %}
  <h2>{{ group.name }}</h2>
  {% for p in group.pages %}<a href="/panduan/{{ p.slug }}">{{ p.title }}</a> {% endfor %}
  {% endfor %}
</nav>
<article class="prose">
  <h1>{{ doc.title }}</h1>
  <ul>{% for h in doc.toc %}<li><a href="#{{ h.id }}">{{ h.text }}</a></li>{% endfor %}</ul>
  {{ doc.html }}
  {% if previous %}<a href="/panduan/{{ previous.slug }}">← {{ previous.title }}</a>{% endif %}
  {% if next %}<a href="/panduan/{{ next.slug }}">{{ next.title }} →</a>{% endif %}
</article>
{% endblock %}
```

- `doc.title` diambil dari `title` di front matter, atau dari judul `#` pertama. `doc.meta`
  berisi semua isi front matter. `doc.toc` berisi judul `##` dan `###` beserta `id`-nya,
  untuk daftar isi.
- `list_markdown_pages()` mengurutkan halaman menurut `order`, lalu nama file. File yang
  diawali `_` (misalnya `_draft.md`) tidak ditampilkan.
- `group_markdown_pages()` mengelompokkan halaman menurut `group` di front matter (halaman
  tanpa `group` masuk "Lainnya"); urutan grup mengikuti halaman pertamanya.
  `adjacent_markdown_pages()` memberi halaman sebelum dan sesudahnya.
- Didukung: CommonMark, tabel, `~~coret~~`, dan blok kode (` ```python `) dengan class
  `language-python`, sehingga bisa diwarnai dengan highlight.js atau Prism.
- `load_markdown_page()` menolak slug seperti `../../.env`, jadi URL tidak bisa membaca file
  di luar folder konten. Hasil render di-cache dan otomatis diperbarui saat file `.md` diubah.
- HTML mentah di dalam Markdown di-escape. Untuk konten yang kamu tulis sendiri dan butuh
  HTML, pakai `load_markdown_page(..., html=True)`; **jangan** untuk input pengguna.
- Class `prose` di `app.css` sudah mengatur tampilan judul, tabel, kode, dan kutipan.

## Mail

```python
from app.core.mail import Message, mail

await mail.send(Message(to="budi@example.com", subject="Halo", text="Isi email"))

# Dengan template app/templates/mail/invoice.html dan/atau invoice.txt (Jinja2)
await mail.send(
    Message.from_template(
        "invoice", to=user.email, subject="Tagihan Anda", context={"total": 150_000}
    )
)
```

- Saat development (`MAIL_DRIVER=log`) email **tidak dikirim**, hanya ditampilkan di console.
- Isi variabel `{{ ... }}` di template `.html` di-escape otomatis. Variabel yang lupa dikirim
  langsung menimbulkan error, bukan email dengan bagian kosong. `{{ app_name }}` selalu tersedia.
- Cek konfigurasi SMTP: `python manage.py mail:test alamat@anda.com`.
- Mengirim email lambat (1 sampai 3 detik). Dari endpoint, kirim lewat [queue](#queue).

## Queue

Untuk pekerjaan lambat (kirim email, olah file, panggil API lain) agar response tetap cepat.
Definisikan task di `app/modules/<modul>/tasks.py`:

```python
from app.core.queue import task


@task(max_attempts=3, backoff=60, timeout=60)
async def send_invoice(order_id: int) -> None: ...
```

Menjalankan:

```python
await send_invoice.dispatch(order.id)  # masuk antrean
await send_invoice.later(300).dispatch(order.id)  # ditunda 5 menit
await send_invoice.on_queue("emails").dispatch(order.id)  # antrean tertentu
await send_invoice.using(db).dispatch(order.id)  # ikut transaksi session db
await send_invoice(order.id)  # langsung, tanpa antrean
```

- Argumen harus bisa diubah ke JSON: kirim `order.id`, **bukan** objek `Order`. Task membaca
  ulang datanya dari database (`async with SessionLocal() as db: ...`).
- Dispatch **setelah** commit, atau pakai `.using(db)` agar job ikut tersimpan saat commit.
  Kalau tidak, worker bisa menjalankan job sebelum datanya ada.
- `QUEUE_DRIVER=sync` (default) menjalankan task langsung saat dispatch, sehingga tidak butuh
  worker. `.later()` diabaikan dan error task langsung terlihat di request.
- `QUEUE_DRIVER=database` menyimpan job di tabel `jobs`. Jalankan worker:
  ```powershell
  python manage.py queue:work                       # antrean "default"
  python manage.py queue:work --queue emails,default  # urutan = prioritas
  ```
  Beberapa worker boleh berjalan bersamaan. Job yang gagal diulang setelah `backoff` detik;
  setelah `max_attempts` kali dipindah ke `failed_jobs` (lihat `queue:failed`, `queue:retry`).
  Jika worker mati di tengah job, job itu diambil ulang setelah `QUEUE_RETRY_AFTER` detik,
  jadi buat task yang aman dijalankan lebih dari sekali.

Contoh nyata: `send_welcome_email` di `app/modules/user/tasks.py`, di-dispatch saat register.

## Cache

```python
from app.core.cache import cache

await cache.set("kurs:usd", 16_250, ttl=600)  # 10 menit; ttl=None = selamanya
await cache.get("kurs:usd")  # None jika tidak ada
await cache.delete("kurs:usd")

# Ambil dari cache; jika belum ada, hitung, simpan, lalu kembalikan
stats = await cache.remember("dashboard:stats", 300, hitung_statistik)
```

- Nilai harus bisa diubah ke JSON. Untuk schema Pydantic simpan
  `model.model_dump(mode="json")`; objek ORM jangan disimpan langsung.
- `remember` yang dipanggil bersamaan untuk key yang sama hanya menghitung sekali. Error tidak
  ikut disimpan.
- `memory` (default) paling cepat, tapi hilang saat restart dan setiap worker server punya cache
  sendiri. `database` dipakai bersama semua worker; jadwalkan `cache:prune`.
- Hapus cache saat datanya berubah (mis. di service setelah update), atau pakai `ttl` pendek.

## Testing dan kualitas kode

```powershell
pytest              # jalankan semua test
ruff check .        # cek kesalahan
ruff format .       # rapikan format
```

`tests/conftest.py` mengaktifkan plugin test dari framework:

```python
pytest_plugins = ["app.core.testing"]
```

Plugin ini memaksa lingkungan test yang aman: database in-memory, queue `sync`, cache
`memory`, dan **email selalu dipalsukan**. Test tidak pernah menyentuh `database.db` atau
server email sungguhan, meskipun `.env` berisi konfigurasi production.

| Fixture / helper | Fungsi |
|---|---|
| `client` | `TestClient` aplikasi dengan database sementara berisi semua tabel |
| `session_factory` | database sementara tersebut (dipakai juga oleh task dan factory) |
| `mail_fake` | `mail_fake.assert_sent(to=..., subject=...)`, `assert_nothing_sent()` |
| `queue_fake` | job dicatat, tidak dijalankan: `assert_dispatched(task)`, `run_all()` |
| `acting_as(client, user)` | kirim request sebagai user tanpa login |

Factory untuk membuat data contoh (letakkan di `app/modules/<modul>/factories.py`):

```python
class ProductFactory(Factory[Product]):
    model = Product

    def definition(self, n: int) -> dict:
        return {"name": f"Produk {n}", "price": 1000 * n}
```

Contoh test:

```python
from app.core.testing import acting_as
from app.modules.user.factories import UserFactory


def test_admin_can_list_users(client):
    acting_as(client, UserFactory().admin().create())
    UserFactory().create_many(3)

    response = client.get("/api/users")

    assert response.json()["meta"]["total"] == 4


def test_register_sends_welcome_email(client, mail_fake):
    client.post("/api/auth/register", json={...})
    mail_fake.assert_sent(to="budi@example.com", subject="Selamat datang")
```

## Menjalankan di production

- Set `APP_ENV=production` dan **`APP_DEBUG=false`**.
- Isi `APP_URL` dengan alamat publik (`https://...`) agar tautan di email benar.
- Isi `SECRET_KEY` yang berbeda dari lingkungan development.
- Isi `CORS_ORIGINS` hanya dengan domain frontend yang sah.
- Jalankan migration sebelum aplikasi baru dinyalakan: `python manage.py migrate`.
- Jalankan server tanpa reload:
  ```bash
  uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips="*"
  ```
  `--proxy-headers` diperlukan jika di belakang reverse proxy (Nginx, Caddy, load balancer)
  agar rate limiting membaca IP asli client. Sesuaikan `--forwarded-allow-ips` dengan IP proxy.
- Mail: `MAIL_DRIVER=smtp` beserta kredensialnya, lalu cek dengan `mail:test`.
- Queue: `QUEUE_DRIVER=database`, lalu jalankan `python manage.py queue:work` sebagai
  layanan yang selalu hidup dan dinyalakan ulang otomatis bila mati (systemd, Supervisor,
  NSSM di Windows, atau Docker `restart: always`). Restart worker setiap deploy agar memakai
  kode terbaru.
- Cache: dengan beberapa worker server, pertimbangkan `CACHE_DRIVER=database`.
- Jadwalkan harian (cron/Task Scheduler): `auth:prune-tokens` dan, jika memakai cache
  database, `cache:prune`.

## Aturan arsitektur

Proyek ini disusun agar `app/core/` suatu saat bisa dipisah menjadi package sendiri.
Karena itu:

1. **`core/` tidak boleh meng-import apa pun dari `modules/`.**
2. Hal yang bisa berbeda antarproyek diatur lewat `Settings`, bukan ditulis langsung di core.
3. Router tidak berisi logika bisnis atau query; router memanggil service.
4. Service mengatur transaksi (`commit`); repository hanya query (`flush`).
5. Nama modul, class, dan fungsi berbahasa Inggris; pesan untuk pengguna berbahasa Indonesia.

## Lisensi

[MIT](LICENSE). Riwayat perubahan ada di [CHANGELOG.md](CHANGELOG.md).

