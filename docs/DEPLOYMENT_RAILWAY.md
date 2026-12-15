# Panduan Deployment KlasiFas di Railway

Dokumen ini menjelaskan konfigurasi dan langkah deployment **KlasiFas** ke platform **Railway**. Konfigurasi ini terpisah dari panduan on-premise ([docs/DEPLOYMENT.md](DEPLOYMENT.md)) sehingga setup Nginx/systemd lokal tetap utuh tanpa perubahan.

---

## 1. File Konfigurasi Railway

| File | Fungsi |
|---|---|
| `railpack.json` | Memberi tahu builder default Railway (**Railpack**) agar menjalankan `pip install --no-cache-dir -r requirements-prod.txt` dan menjalankan Gunicorn lewat `wsgi:app` dengan bind `0.0.0.0:${PORT:-8000}`. |
| `deploy/gunicorn.railway.conf.py` | Konfigurasi Gunicorn khusus Railway (bind `0.0.0.0:$PORT`, `workers=1` default agar rate limiter in-memory akurat untuk MVP, `timeout=60`, `preload_app=False`, dan `forwarded_allow_ips="*"`). |
| `.python-version` | Mengunci runtime Python `3.11` untuk Railpack. |
| `wsgi.py` | Entrypoint produksi `app = create_app("production")`. |
| `requirements-prod.txt` | Daftar dependensi produksi termasuk `gunicorn` dan `psycopg[binary]`. |

---

## 2. Environment Variables di Railway

Setel variabel berikut pada tab **Variables** di service web Railway:

### 2.1 Wajib Disiapkan

| Variabel | Contoh / Format | Keterangan |
|---|---|---|
| `FLASK_CONFIG` | `production` | Wajib disetel eksplisit agar perintah CLI Flask (`db upgrade`, `create-staff`) memakai `ProductionConfig` tanpa *silent fallback*. |
| `SECRET_KEY` | `<64 karakter hex>` | Wajib tepat **64 karakter heksadesimal** (32 bytes). Generate dengan `python -c "import secrets; print(secrets.token_hex(32))"`. Jangan pakai nilai development. |
| `DATABASE_URL` | `${{Postgres.DATABASE_URL}}` | Hubungkan langsung ke service PostgreSQL Railway menggunakan *Variable Reference*. Pastikan skema URL `postgresql://...` atau `postgresql+psycopg://...` (bukan `postgres://`). |

### 2.2 Opsional (Proxy)

| Variabel | Default | Keterangan |
|---|---|---|
| `TRUSTED_PROXIES_COUNT` | `0` | Mengatur jumlah proxy tepercaya untuk header `X-Forwarded-For` melalui Werkzeug `ProxyFix`. Nilai lebih dari `0` mengaktifkan `ProxyFix` pada aplikasi. Variabel ini bukan syarat agar rate limiter membaca IP klien Railway. Rate limiter KlasiFas menggunakan header `X-Real-IP` dan sengaja tidak mempercayai `X-Forwarded-For`. Jangan mengubah nilai ini tanpa memahami rantai proxy dan sumber header yang dipercaya. |

### 2.3 Opsional (Chatbot, ML, & Tuning Gunicorn)

| Variabel | Default | Keterangan |
|---|---|---|
| `GEMINI_API_KEY` | *(kosong)* | Mengaktifkan fallback Gemini pada widget chatbot (`/chatbot/pesan`). Jika kosong, FAQ-first tetap berjalan; bila FAQ tidak cocok, endpoint tetap mengembalikan `200` dengan `source=fallback` dan pesan fallback aman (bukan `503`). |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Model Gemini yang digunakan oleh service chatbot. |
| `GEMINI_TIMEOUT_SECONDS` | `12` | Batas waktu panggilan Gemini dalam detik (`>= 1`). |
| `ML_CONFIDENCE_THRESHOLD` | `0.60` | Ambang batas keyakinan Naive Bayes pada rentang `0.0`–`1.0`. |
| `TRACK_RATE_LIMIT_PER_MINUTE` | `15` | Batas permintaan `/lacak` per menit per IP (`>= 1`). |
| `TRACK_RATE_LIMIT_WINDOW_SECONDS` | `60` | Jendela waktu rate limiter `/lacak` dalam detik (`>= 1`). |
| `GUNICORN_WORKERS` | `1` | Jumlah worker Gunicorn. Biarkan `1` untuk MVP agar rate limiter in-memory tidak berlipat; nilai `>1` memerlukan limiter eksternal. |
| `GUNICORN_TIMEOUT` | `60` | Batas waktu respons worker dalam detik. |
| `GUNICORN_LOG_LEVEL` | `info` | Level log Gunicorn (`debug`, `info`, `warning`, `error`). |

> **Catatan `PORT`:** Railway menyuntikkan variabel `PORT` secara otomatis saat runtime. Jangan menimpa `PORT` secara manual di Variables kecuali ada kebutuhan khusus.

---

## 3. Langkah Deployment di Railway

1. **Tambahkan Database PostgreSQL:**
   - Di project Railway, klik **New** &rarr; **Database** &rarr; **Add PostgreSQL**.
2. **Hubungkan Service Web (GitHub Repo):**
   - Pastikan *Root Directory* mengarah ke folder proyek KlasiFas (tempat `wsgi.py`, `railpack.json`, dan `requirements-prod.txt` berada).
   - Railpack otomatis membaca `railpack.json` dan `.python-version` (`3.11`), memasang `requirements-prod.txt`, lalu menjalankan:
     ```bash
     gunicorn --config deploy/gunicorn.railway.conf.py --bind 0.0.0.0:${PORT:-8000} wsgi:app
     ```
   - *(Fallback jika service memakai Nixpacks)*: Setel **Build Command** menjadi `pip install -r requirements-prod.txt` dan **Start Command** menjadi `gunicorn --config deploy/gunicorn.railway.conf.py --bind 0.0.0.0:$PORT wsgi:app` di Settings.
3. **Isi Environment Variables:**
   - Masukkan `FLASK_CONFIG`, `SECRET_KEY`, `DATABASE_URL` (`${{Postgres.DATABASE_URL}}`), serta variabel opsional seperti `GEMINI_API_KEY`. `TRUSTED_PROXIES_COUNT` tidak perlu disetel untuk konfigurasi rate limiter standar.
4. **Jalankan Migrasi Database:**
   - **Jika database masih mencatat revision legacy `0003_add_ticket_photo_constraints`** (33 karakter), normalisasi dulu sebelum upgrade:
     ```bash
     flask --app wsgi:app adopt-legacy-revision
     ```
     Perintah ini idempoten: hanya mengubah baris `alembic_version` yang tepat bernilai `0003_add_ticket_photo_constraints` menjadi `0003_ticket_photo_constraints`, setelah memastikan tabel `alembic_version` berisi satu baris dan kedua constraint foto (`ck_tickets_photo_size_bytes`, `ck_tickets_photo_mime_type`) sudah ada. Revision lain atau kondisi tidak aman akan di-no-op/dibatalkan dengan transaksi. Tidak berjalan otomatis saat startup.
   - **Opsi A (Pre-deploy Command di Railway Dashboard):** Setel **Pre-deploy Command** pada Settings service menjadi:
     ```bash
     flask --app wsgi:app adopt-legacy-revision && flask --app wsgi:app db upgrade
     ```
   - **Opsi B (Manual lewat Railway CLI):**
     ```bash
     railway run flask --app wsgi:app adopt-legacy-revision
     railway run flask --app wsgi:app db upgrade
     ```
5. **Provisioning Akun Awal Staf & Pelapor:**
   - Registrasi publik tidak tersedia. Buat akun awal melalui Railway CLI:
     ```bash
     railway run flask --app wsgi:app create-staff --username admin.sarpras --role admin_sarpras --full-name "Admin Sarpras FTII"
     railway run flask --app wsgi:app create-reporter --username pelapor.ftii --full-name "Pelapor FTII"
     ```

---

## 4. Catatan Operasional Penting

- **Healthcheck Path:** Endpoint root `GET /` mengembalikan redirect HTTP `302` ke `/auth/pelapor/login`. Jika Anda mengaktifkan *HTTP Healthcheck* pada Railway Settings, gunakan `/auth/pelapor/login` atau `/lapor` (keduanya mengembalikan HTTP `200`).
- **Penyimpanan Foto Unggahan (`uploads/`):** Filesystem container Railway bersifat *ephemeral* (terhapus saat redeploy). Jika foto bukti tiket harus bertahan antar deploy, pasang **Railway Volume** pada mount path `/app/uploads` dan pertahankan jumlah replica web service tetap **1**.
- **Artefak Model ML (`.joblib`):** File `*.joblib` dikecualikan oleh `.gitignore`. Jika artefak model belum tersedia di container, sistem tetap menerima laporan melalui mekanisme *fallback* verifikasi manual sesuai FR-10.
- **Rate Limiter:** Pembatasan frekuensi menggunakan `SlidingWindowRateLimiter` di memori dan berjalan per proses worker/instance. Untuk MVP, gunakan **1 replica** dan `GUNICORN_WORKERS=1`. Batas yang diterapkan meliputi pelacakan tiket (`/lacak`) 15 request/menit/IP, chatbot 10 request/menit/IP, kuota panggilan Gemini 300 request/hari, dan pengiriman laporan 10 request/menit. Karena limiter berjalan di memori, penambahan worker atau replica dapat membuat batas tersebut berlaku terpisah. Gunakan limiter eksternal (misalnya Redis) jika ingin batas terkoordinasi lintas worker/replica.
- **Retensi Chat Log 90 Hari (Cron Service):** Untuk menjalankan pembersihan fisik terjadwal di Railway, buat *Cron Service* terpisah pada repo yang sama dengan jadwal harian `15 18 * * *` (18:15 UTC / 01:15 WIB), kebijakan restart *Never*, env `FLASK_CONFIG`, `SECRET_KEY`, `DATABASE_URL` yang sama, dan Start Command:
  ```bash
  flask --app wsgi:app purge-chat-logs --batch-size 500
  ```
- **Adopsi Revision Legacy 0003:** `alembic_version.version_num` berukuran `varchar(32)`, sedangkan ID legacy `0003_add_ticket_photo_constraints` panjangnya 33 karakter. Database yang masih mencatat ID tersebut tidak dapat di-upgrade normal. Jalankan `flask --app wsgi:app adopt-legacy-revision` sekali sebelum `flask db upgrade`. Operasi bersifat idempoten, memakai satu transaksi (rollback bila validasi gagal), dan tidak dijalankan otomatis saat startup. Revision lain di-no-op.
