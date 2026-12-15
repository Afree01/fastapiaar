# Changelog

Semua perubahan penting dicatat di file ini.

Format mengikuti [Keep a Changelog](https://keepachangelog.com/id-ID/1.1.0/), dan versi
mengikuti [Semantic Versioning](https://semver.org/lang/id/):

- **MAJOR** (1.0.0 → 2.0.0): perubahan yang bisa merusak proyek yang sudah ada
- **MINOR** (0.1.0 → 0.2.0): fitur baru yang tetap kompatibel
- **PATCH** (0.1.0 → 0.1.1): perbaikan bug

Selama versi masih 0.x, perubahan MINOR boleh berisi perubahan yang tidak kompatibel;
semuanya akan ditandai **Perlu tindakan** di bawah.

## [Belum dirilis]

### Ditambahkan

- **Lupa password**: `POST /api/auth/forgot-password` dan `POST /api/auth/reset-password`,
  email reset lewat queue, dan halaman bawaan `/reset-password`. Token acak sekali pakai
  (disimpan sebagai hash, berlaku 60 menit), tidak membocorkan email terdaftar, jeda antar
  email per akun, dan semua sesi login diakhiri setelah reset. `auth:prune-tokens` ikut
  menghapus token reset kedaluwarsa. Konfigurasi baru: `APP_URL`, `PASSWORD_RESET_URL`,
  `PASSWORD_RESET_EXPIRE_MINUTES`, `PASSWORD_RESET_THROTTLE_SECONDS`.
- **Ganti password** saat login: `POST /api/auth/change-password` (wajib password lama, rate
  limit). Perangkat ini mendapat token baru, perangkat lain dikeluarkan.
- Email pemberitahuan `Password Anda telah diubah` setelah ganti password maupun reset password.

**Perlu tindakan:** jalankan `python manage.py migrate` (tabel baru `password_reset_tokens`).

## [0.2.0] - 2026-12-15

Halaman web dan Markdown: framework kini bisa menyajikan halaman HTML dan situs
dokumentasi/blog dari file `.md`, selain API JSON. Tidak ada perubahan yang merusak proyek
yang sudah ada.

**Perlu tindakan:** jalankan `pip install -e ".[dev]"` untuk memasang dependensi baru.

### Ditambahkan

- **Halaman web (view)**: `web.py` di setiap modul untuk halaman HTML (tanpa prefix `/api`,
  tidak tampil di `/docs`), `view(request, "nama.html", {...})` dengan template Jinja2 dari
  `app/templates/views/` atau folder `templates/` milik modul, layout dasar, file statis di
  `/static` dengan helper `static()`, dan halaman error HTML untuk browser
  (`errors/<kode>.html`). Konfigurasi baru: `VIEWS_DIR`, `STATIC_DIR`, `STATIC_URL`.
- Modul contoh `home` dengan halaman beranda `/`.
- **Markdown**: filter template `| markdown`, `load_markdown_page()` untuk konten dari file
  `.md` (front matter, judul, daftar isi, aman dari path traversal, cache otomatis), dan
  `list_markdown_pages()` untuk menu navigasi. Mendukung tabel dan coretan; HTML mentah
  di-escape secara default. Dependensi baru: `markdown-it-py`, `mdit-py-plugins`.
- Navigasi situs Markdown: `group_markdown_pages()` (menu per `group` di front matter) dan
  `adjacent_markdown_pages()` (tombol sebelumnya/berikutnya).
- Block `main_class` di layout dasar untuk halaman dengan tata letak sendiri.

### Diubah

- Error untuk **browser** (header `Accept: text/html`) di URL di luar `API_PREFIX` kini tampil
  sebagai halaman HTML, bukan JSON. Request ke `/api/...` dan client non-browser tetap mendapat
  JSON seperti sebelumnya.

## [0.1.0] - 2026-12-15

Rilis pertama.

### Ditambahkan

- **Struktur dan konvensi**: proyek modular per fitur (`app/modules/<nama>`), auto-discovery
  router, model, task, dan perintah CLI; konfigurasi lewat `.env` (pydantic-settings);
  pemisahan `app/core` (framework) dan `app/modules` (aplikasi).
- **CLI `manage.py`**: `serve`, `make:module` (CRUD lengkap, default wajib login, opsi
  `--public`), `make:migration`, `migrate`, `migrate:rollback`, `migrate:status`,
  `key:generate`.
- **Database**: SQLAlchemy async dengan SQLite sebagai default; migration Alembic dengan nama
  file bergaya Laravel dan batch mode untuk SQLite; kolom `created_at`/`updated_at` otomatis;
  waktu selalu dalam UTC.
- **CRUD generik**: `BaseRepository` dan `BaseService` dengan pagination
  (`{"data": [...], "meta": {...}}`) dan partial update.
- **Error dan validasi berbahasa Indonesia**: `NotFoundError`, `ConflictError`, dan lain-lain
  menjadi `{"detail": "..."}`; pesan validasi 422 diterjemahkan; error tak terduga tidak
  membocorkan detail saat `APP_DEBUG=false`.
- **Autentikasi**: register, login dengan email, JWT access token, refresh token dengan rotation
  dan deteksi pemakaian ulang, logout, role `admin`/`user`; manajemen user khusus admin;
  perintah `user:create` dan `auth:prune-tokens`.
- **Keamanan**: hash password Argon2, rate limiting untuk login dan register, CORS lewat
  konfigurasi.
- **Mail**: driver `log` dan `smtp`, template Jinja2, perintah `mail:test`.
- **Queue**: decorator `@task`, driver `sync` dan `database`, worker dengan retry dan
  `failed_jobs`; perintah `queue:work`, `queue:failed`, `queue:retry`, `queue:flush`.
  Email selamat datang dikirim lewat queue saat register.
- **Cache**: driver `memory` dan `database`, `cache.remember()`; perintah `cache:clear` dan
  `cache:prune`.
- **Alat bantu test**: plugin pytest (`app.core.testing`) dengan lingkungan test yang aman,
  fixture `client`, `session_factory`, `mail_fake`, `queue_fake`, helper `acting_as()`, dan
  `Factory` untuk data contoh.

[Belum dirilis]: https://github.com/Afree01/fastapiaar/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/Afree01/fastapiaar/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/Afree01/fastapiaar/releases/tag/v0.1.0
