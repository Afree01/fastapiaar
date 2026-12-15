# FastAPI AAR

Kerangka proyek ringan bergaya Laravel/Django di atas [FastAPI](https://fastapi.tiangolo.com).
FastAPI tetap dipakai apa adanya; yang ditambahkan adalah struktur, konvensi, CLI, dan
base class supaya fitur baru bisa dibuat cepat dan seragam.

**Fitur:** struktur modular per fitur · auto-discovery router, model, dan perintah CLI ·
CLI `manage.py` (generator modul, migration, server) · CRUD generik dengan pagination ·
error dan pesan validasi berbahasa Indonesia · autentikasi JWT dengan refresh token dan role ·
rate limiting · CORS.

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
│   │   ├── cli.py          # perintah manage.py
│   │   └── templates/      # template untuk make:module
│   └── modules/            # ← aplikasi: satu folder per fitur
│       ├── auth/           # login, register, refresh, logout, me
│       ├── user/           # model User + manajemen user (admin)
│       └── health/         # GET /api/health
└── tests/
```

Setiap modul berisi file-file berikut (semuanya opsional kecuali `router.py` untuk endpoint):

| File | Isi |
|---|---|
| `router.py` | endpoint; hanya menerima request dan memanggil service |
| `schemas.py` | schema Pydantic untuk input dan output |
| `models.py` | model tabel (SQLAlchemy) |
| `service.py` | logika bisnis dan transaksi (commit) |
| `repository.py` | query database |
| `commands.py` | perintah CLI tambahan untuk modul ini |

Router, model, dan perintah CLI di setiap modul **terdaftar otomatis**; tidak perlu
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
| `auth:prune-tokens` | hapus refresh token kedaluwarsa/dicabut (cocok dijadwalkan harian) |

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
| `RATE_LIMIT_ENABLED` | `true` | aktif/nonaktifkan rate limiting |
| `AUTH_RATE_LIMIT` | `5/minute` | batas login dan register per IP |
| `CORS_ORIGINS` | *(kosong)* | origin frontend, pisahkan dengan koma |
| `CORS_ALLOW_CREDENTIALS` | `false` | hanya perlu `true` jika memakai cookie |
| `PAGINATION_PER_PAGE` | `15` | jumlah data per halaman default |
| `PAGINATION_MAX_PER_PAGE` | `100` | batas maksimum `per_page` |
| `DATABASE_URL` | SQLite `./database.db` | lihat contoh di `.env.example` |
| `DB_ECHO` | `false` | tampilkan query SQL di log |
| `MODULE_AUTH_DEPENDENCY` | `app.modules.auth.dependencies:require_login` | proteksi yang dipasang `make:module`; kosongkan agar modul baru publik |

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

Melindungi endpoint. Di FastAPI, peran "route middleware" Laravel (`auth:sanctum`) dijalankan
oleh **dependency**, bukan middleware. Dependency bisa memberikan objek `user` ke endpoint dan
otomatis tampil (ikon gembok) di `/docs`:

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
- Registrasi publik selalu menghasilkan role `user`. Admin dibuat lewat `user:create --admin`
  atau oleh admin lain di `/api/users`.
- Mengganti `SECRET_KEY` membuat semua access token tidak berlaku.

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

## Testing dan kualitas kode

```powershell
pytest              # jalankan semua test
ruff check .        # cek kesalahan
ruff format .       # rapikan format
```

Test memakai database sementara; `database.db` tidak tersentuh. Fixture `client` dan
`session_factory` di `tests/conftest.py` siap dipakai untuk test modul baru.

## Menjalankan di production

- Set `APP_ENV=production` dan **`APP_DEBUG=false`**.
- Isi `SECRET_KEY` yang berbeda dari lingkungan development.
- Isi `CORS_ORIGINS` hanya dengan domain frontend yang sah.
- Jalankan migration sebelum aplikasi baru dinyalakan: `python manage.py migrate`.
- Jalankan server tanpa reload:
  ```bash
  uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips="*"
  ```
  `--proxy-headers` diperlukan jika di belakang reverse proxy (Nginx, Caddy, load balancer)
  agar rate limiting membaca IP asli client. Sesuaikan `--forwarded-allow-ips` dengan IP proxy.
- Jadwalkan `python manage.py auth:prune-tokens` (mis. harian lewat cron/Task Scheduler).

## Aturan arsitektur

Proyek ini disusun agar `app/core/` suatu saat bisa dipisah menjadi package sendiri.
Karena itu:

1. **`core/` tidak boleh meng-import apa pun dari `modules/`.**
2. Hal yang bisa berbeda antarproyek diatur lewat `Settings`, bukan ditulis langsung di core.
3. Router tidak berisi logika bisnis atau query; router memanggil service.
4. Service mengatur transaksi (`commit`); repository hanya query (`flush`).
5. Nama modul, class, dan fungsi berbahasa Inggris; pesan untuk pengguna berbahasa Indonesia.
