---
name: KlasiFas Design System
version: 2.1.1
canonical: true
status: consolidated-design-handoff
product: KlasiFas
institution: FTII UHAMKA
device_targets:
  desktop: 1440px
  mobile: 390px
---

# KlasiFas — Canonical Design System

Dokumen ini menjadi satu acuan desain kanonis tunggal untuk seluruh role KlasiFas yang disintesis dari kebutuhan antarmuka FTII UHAMKA. Aturan role di bawah disusun terpisah agar batasan RBAC satu role tidak tertukar dengan role lain.

**Cakupan produk:** sistem akademik MVP untuk pelaporan, klasifikasi, pemantauan, verifikasi, penugasan, dan tindak lanjut keluhan fasilitas di Gedung FTII UHAMKA, Lantai 1–4. Dokumen ini adalah spesifikasi desain, bukan bukti bahwa seluruh fitur, data, model ML, SLA, integrasi, atau infrastruktur sudah berjalan.

## 1. Prinsip kanonis

1. Satu identitas produk: **KlasiFas — FTII UHAMKA**.
2. Gunakan satu logo resmi UHAMKA saja (`logo-uhamka.png` dari aset lokal proyek); jangan menumpuk logo atau menggunakan placeholder/URL eksternal.
3. Satu gedung: **Gedung FTII**. Pilihan lantai hanya **Lantai 1–4**.
4. Empat status tiket resmi: **Baru → Terverifikasi → Diproses → Selesai**. Penugasan teknisi bukan status kelima.
5. Kategori yang dipilih pelapor adalah informasi awal opsional. Kategori operasional berasal dari rekomendasi Naive Bayes dan verifikasi/koreksi Admin Sarpras.
6. Dashboard Pimpinan bersifat read-only dan hanya menampilkan agregat yang menjaga privasi.
7. Teknisi hanya dapat mengakses tiket yang ditugaskan kepadanya; tidak dapat mengubah kategori terverifikasi atau membaca Audit Log operasional.
8. Admin Sarpras adalah satu-satunya role yang memiliki akses baca ke Audit Log operasional.
9. Jangan menampilkan metrik, SLA, akurasi model, confidence, kontak, integrasi, SOP, atau klaim keamanan yang belum dibuktikan oleh implementasi/dokumen proyek.
10. Seluruh data pada mockup harus diberi label **Data Sampel Ilustratif MVP**. Jangan menganggap angka mockup sebagai data aktual.
11. Direktori referensi desain `docs/ui-ux-reference/stitch/` berstatus **arsip visual historis**, bukan spesifikasi implementasi kanonis. Seluruh implementasi antarmuka wajib mengacu pada dokumen ini dan token lokal proyek.

## 2. Visual tokens

### 2.1 Warna

Nilai warna disinkronkan secara presisi dengan variabel CSS aktif pada [`app/static/css/klasifas.css`](file:///d:/Project%20Capstone/Klasifas/app/static/css/klasifas.css):

| Token | Nilai Hex | Variabel CSS | Penggunaan |
|---|---|---|---|
| Primary | `#0C356A` | `--kf-primary` | Warna primer FTII Navy, tombol utama, tautan aktif |
| Primary dark | `#082245` | `--kf-primary-dark` | State hover/pressed tombol primer |
| Primary soft | `#E6EEF9` | `--kf-primary-soft` | Background aksen primer lembut |
| Secondary | `#FFC436` | `--kf-secondary` | Warna sekunder Kuning Emas UHAMKA, aksen sorotan |
| Secondary dark | `#D4A017` | `--kf-secondary-dark` | State hover/aksen sekunder gelap |
| Secondary soft | `#FFF6DD` | `--kf-secondary-soft` | Background aksen sekunder lembut |
| Internal sidebar | `#0B192C` | `--kf-sidebar-bg` | Navigasi sidebar internal staf |
| Background | `#F6F8FA` | `--kf-background` | Latar kanvas aplikasi utama |
| Surface | `#FFFFFF` | `--kf-surface` | Kartu putih, form panel, modal surface |
| Surface subtle | `#F1F4F9` | `--kf-surface-subtle` | Surface panel dan area sekunder |
| Text primary | `#1F2937` | `--kf-text` | Teks utama berkontras tinggi |
| Text muted | `#4B5563` | `--kf-text-muted` | Teks sekunder, label pembantu, deskripsi |
| Border default | `#E5E7EB` | `--kf-border` | Garis pembatas kartu dan kontainer default |
| Border strong | `#D1D5DB` | `--kf-border-strong` | Border form kontrol dan penegas batas |
| Focus ring | `rgba(12, 53, 106, 0.15)` | `--kf-focus-ring` | Aksen cincin fokus aksesibilitas keyboard |

### 2.2 Status tiket

| Status | Teks / Aksen | Latar Badge | Variabel Token | Makna Operasional |
|---|---|---|---|---|
| Baru | `#0369A1` / `#64748B` | `#E0F2FE` | `--kf-status-baru-bg/text` | Laporan baru diterima sistem |
| Terverifikasi | `#B45309` / `#D97706` | `#FEF3C7` | `--kf-status-verif-bg/text` | Kategori diverifikasi Admin Sarpras |
| Diproses | `#5B21B6` / `#2563EB` | `#EDE9FE` | `--kf-status-proses-bg/text` | Pekerjaan fisik ditangani Teknisi |
| Selesai | `#065F46` / `#059669` | `#D1FAE5` | `--kf-status-selesai-bg/text` | Tindakan tuntas dan tiket ditutup |

Warna status harus konsisten di badge, timeline, tabel, kartu, chart legend, dan mobile view. Jangan menciptakan status tambahan seperti “Ditugaskan”.

### 2.3 Tipografi

- Font utama: **`Public Sans`** (tersedia lokal dalam format WOFF2 di `app/static/fonts/public-sans/` dengan lisensi OFL lokal), fallback `system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif`.
- Bobot font yang tersedia: Regular (400), Medium (500), SemiBold (600), dan Bold (700).
- Font monospace: `SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace` (tersedia via token `--kf-font-monospace`), khusus untuk kode tiket dan token akses bila membantu keterbacaan.
- H1: 28px / 1.25 / 700.
- H2: 22px / 1.3 / 700.
- H3: 18px / 1.35 / 600.
- Body: 14px / 1.5 / 400.
- Small: 12px / 1.4 / 500.
- Caption: 11px / 1.3 / 600.

### 2.4 Layout dan komponen

| Elemen | Desktop | Mobile |
|---|---:|---:|
| Target viewport | 1440px | 390px |
| Sidebar expanded | 250px | Tidak digunakan sebagai sidebar permanen |
| Sidebar collapsed | 72px | Drawer/menu responsif |
| Topbar internal | 64px | Header 56px |
| Bottom navigation | — | 64px bila sesuai pola role |
| Minimum touch target | — | 48px |

- Gunakan light content area dengan dark navy internal navigation (Premium Modern + Hybrid).
- Gunakan radius, spacing, shadow, dan komponen bersama secara konsisten; hindari dekorasi berlebihan.
- Layout desktop dan mobile harus memiliki field, label, kategori, status, serta aturan bisnis yang sama.
- Jangan menambahkan menu mobile yang tidak memiliki halaman/aksi aktual.

## 3. Motion & Interaction

Motion & Interaction adalah spesifikasi lintas halaman, bukan halaman/fitur produk tersendiri.

- Navigasi sidebar: transisi lebar 250px ↔ 72px; mobile drawer hanya saat diperlukan.
- Button: hover, focus-visible, pressed, disabled, dan loading.
- Form: focus, validation, upload preview, submission, success, dan error.
- KPI/chart: animasi singkat dan tidak menghalangi pembacaan data.
- Toast/dialog: feedback jelas, dapat diakses keyboard, dan tidak menutupi aksi penting.
- Skeleton hanya saat data benar-benar sedang dimuat; jangan gunakan sebagai dekorasi permanen.
- Terapkan `prefers-reduced-motion`: nonaktifkan animasi non-esensial, looping shimmer, scaling, dan perpindahan spasial; informasi tetap tersedia tanpa animasi.
- Jangan menyalin prototipe HTML Stitch langsung ke Flask. Implementasi menggunakan CSS/JS lokal proyek, bukan CDN eksternal.

## 4. Arsitektur role dan batas akses

### 4.1 Pelapor (publik)

**Halaman:** Form Pelaporan, Tanda Terima, Pelacakan Tiket, Hybrid AI Chatbot, Riwayat Chat.

- Tidak memerlukan login staf.
- Mengirim laporan untuk Gedung FTII; lantai dropdown Lantai 1–4; nama ruang free-text; detail lokasi tambahan opsional.
- Kategori pilihan pelapor bersifat opsional dan informasional.
- Foto bukti opsional.
- Chatbot tersedia untuk pengunjung anonim dan Pelapor login. Anonim boleh bertanya, tetapi tidak memiliki riwayat tersimpan.
- Pelapor login dapat membuka Riwayat Chat miliknya; jangan tampilkan tautan riwayat untuk anonim.
- Setelah laporan berhasil, tampilkan kode tiket resmi (format `KF-XXXXXX`) dan token rahasia 128-bit (`token_urlsafe(16)`, sekitar 22 karakter URL-safe base64). Nilai hash SHA-256 (64 karakter heksadesimal) disimpan di basis data, sedangkan token asli hanya diperlihatkan satu kali pada tanda terima konfirmasi.
- Pelacakan memerlukan kombinasi kode tiket + token rahasia yang valid.
- Hanya tampilkan tiket yang cocok dengan kedua kredensial tersebut. Jangan bocorkan nama/identitas pelapor, tiket orang lain, atau informasi internal.
- Jangan tampilkan tombol simulasi/testing pada UI produksi.

### 4.2 Admin Sarpras

**Halaman:** Antrean Tiket, Verifikasi & Penugasan, Audit Log, Kelola FAQ, Chat Log.

- Memantau antrean laporan.
- Meninjau deskripsi dan rekomendasi kategori Naive Bayes.
- Memverifikasi atau mengoreksi kategori resmi.
- Menetapkan teknisi/responsible person.
- Memantau perubahan status dan tindak lanjut.
- Memiliki akses baca Audit Log operasional.
- Mengelola FAQ per kategori K1-K7. Kategori resmi tidak dapat ditambah, diubah, atau dihapus dari layar ini.
- Melihat seluruh Chat Log Pelapor. Jangan menampilkan aksi edit/hapus isi Chat Log.
- Hanya gunakan filter, kategori, prioritas, SLA, ekspor, atau metrik jika benar-benar didukung PRD/backend. Jangan mengarang angka, target SLA, atau akurasi model.

### 4.3 Teknisi

**Halaman:** Dashboard Tugas, Detail Tiket/Pembaruan Progres.

- Hanya melihat tiket yang ditugaskan kepada akun teknisi tersebut.
- Kategori resmi read-only; tidak dapat memverifikasi atau mengubah kategori.
- Tidak dapat membuka Audit Log operasional.
- Tidak memiliki akses ke Chat Log chatbot, FAQ admin, maupun menu chatbot.
- Catatan tindakan lapangan wajib diisi, tanpa batas minimum karakter arbitrer.
- Foto dokumentasi hasil pekerjaan opsional.
- Aksi progres yang ditampilkan mengikuti workflow aktual; desain saat ini membedakan “Tetap Diproses” dan “Selesaikan Pekerjaan”.
- Penugasan teknisi adalah atribut penanggung jawab, bukan status tiket.
- Jangan menambahkan SLA countdown, prioritas PBM, inventaris/suku cadang, SOP khusus, atau metrik performa yang belum didukung proyek.

### 4.4 Pimpinan/Kaprodi

**Halaman:** Dashboard Pemantauan Manajerial.

- Read-only; tidak ada aksi edit, verifikasi, penugasan, atau perubahan status.
- Menampilkan agregat jumlah tiket, distribusi status, tren, kategori, dan lantai hanya jika datanya tersedia dan definisinya jelas.
- Menjaga privasi: jangan menampilkan identitas atau deskripsi yang dapat mengidentifikasi pelapor.
- Hindari angka contoh yang tampak seperti data produksi; labeli data sampel dengan jelas.
- Tidak mengakses detail identitas, Audit Log operasional, FAQ admin, atau Chat Log chatbot.

### 4.5 Login Staf, Login Pelapor, dan Registrasi Pelapor

- Satu halaman autentikasi untuk Admin Sarpras, Teknisi, dan Pimpinan/Kaprodi.
- Halaman login pelapor terpisah dari login staf. Pelapor tidak diarahkan ke login staf.
- Login pelapor memakai pola form, CSRF, dan pesan gagal generik yang sama dengan login staf.
- Sesi pelapor terpisah dan tidak menampilkan navigasi internal staf.
- Saat sesi pelapor aktif, halaman pelaporan menampilkan identitas pelapor dan tombol Logout POST ber-CSRF; badge "Tanpa login" hanya untuk pengunjung anonim.
- Halaman login pelapor menyediakan tautan "Login sebagai Staf" ke `/auth/login` di bawah form, akses "Laporkan tanpa login" ke `/lapor`, dan tautan "Daftar akun pelapor" ke `/auth/pelapor/daftar`.
- Halaman login staf menyediakan tautan "Login sebagai Pelapor" ke `/auth/pelapor/login` di bawah form.
- Field login Pelapor menerima NIM 10 digit; akun Pelapor lama tetap dapat memakai username lama.
- Field dan aturan validasi harus mengikuti mekanisme autentikasi Flask yang sudah ada.
- Halaman registrasi Pelapor memakai pola form dan CSRF login: nama lengkap, NIM 10 digit, program studi, angkatan, email pribadi, password, konfirmasi password.
- Registrasi hanya untuk role `reporter`; akun staf tidak memiliki form registrasi dan tetap dibuat melalui CLI sebelum registrasi publik dibuka.
- NIM unik global dan tidak dipakai sebagai username. Username Pelapor baru dibuat acak; akun lama tetap memakai username.
- Program studi dropdown: STI, Teknik Informatika, Teknik Mesin, Teknik Elektro, Teknologi Rekayasa Mekatronika; simpan kode STI/TI/TM/TE/TRM.
- Angkatan 4 digit tahun 2000-2026. Email wajib, lowercase, dan unik case-insensitive.
- Password 12-128 karakter. Registrasi memakai rate limit 10/IP/jam dan 3/NIM/jam; pesan duplikat NIM/email eksplisit.
- Registrasi sukses diarahkan ke login Pelapor; tidak ada auto-login. Akun langsung aktif.
- NIM hanya tampil pada profil pemilik. Dashboard, sapaan, dan Chat Log memakai nama lengkap/username internal.
- Tidak ada OTP, verifikasi email, atau reset password pada alur ini.
- Jangan menambahkan SSO, integrasi direktori, MFA, atau aturan password baru di luar keputusan FR-14.
- Pesan gagal login tidak boleh membocorkan apakah identifier terdaftar; registrasi tetap menampilkan pesan duplikat eksplisit sesuai keputusan FR-14.

### 4.6 Hybrid AI Chatbot (FR-11 s.d. FR-13)

**Halaman dan komponen:**

- Widget chatbot mengambang di halaman publik dan portal Pelapor.
- Panel Riwayat Chat Pelapor.
- Halaman Admin Sarpras: Kelola FAQ dan Chat Log.

**Widget chatbot:**

- Judul "Asisten KlasiFas"; subjudul wajib menyatakan jawaban AI dapat keliru.
- Selector kategori K1-K7. Kategori hanya untuk mempersempit FAQ; bukan kategori tiket final.
- Chip FAQ yang berasal dari FAQ aktif kategori terpilih.
- Area pesan memakai `role="log"` dan `aria-live="polite"`.
- Input teks maksimal 1000 karakter; UI menampilkan hitungan karakter dan server menolak kelebihan. History maksimal 6 item x 1500 karakter; jawaban AI maksimal 512 token.
- Tombol kirim memiliki label aksesibel; Enter mengirim, Shift+Enter membuat baris baru.
- Semua teks pesan dirender sebagai teks, bukan HTML.
- Status sumber jawaban boleh ditampilkan halus: FAQ, AI, atau fallback. Jangan menampilkan skor internal, prompt, model, atau detail API.
- Untuk anonim: tampilkan catatan "Riwayat tidak disimpan. Masuk sebagai Pelapor untuk menyimpan riwayat."
- Untuk Pelapor login: tampilkan tautan "Riwayat Chat".
- Jangan tampilkan aksi buat/ubah tiket dari chatbot.

**Riwayat Chat Pelapor:**

- Hanya menampilkan data milik Pelapor login.
- Urutkan terbaru lebih dahulu; gunakan pagination atau daftar bertahap.
- Tampilkan pertanyaan (maksimal 1000 karakter), jawaban (maksimal 2000 karakter), kategori, sumber, dan waktu.
- Empty state dengan ajakan membuka chatbot.
- Tidak ada pencarian lintas pengguna, ekspor, atau detail pengguna lain.

**Kelola FAQ Admin:**

- Daftar FAQ dengan filter kategori K1-K7 dan status aktif/nonaktif.
- Form tambah/ubah: kategori, pertanyaan (maksimal 200), jawaban (maksimal 1000), keyword (maksimal 500 total/20 term/40 karakter per term), status aktif, urutan.
- Kategori bersifat pilihan tetap; jangan sediakan tombol tambah/ubah/hapus kategori.
- Aksi nonaktifkan memakai konfirmasi dan POST ber-CSRF. Jangan hard delete jika masih direferensikan Chat Log.
- Tampilkan empty state dan pesan validasi server-side.

**Chat Log Admin:**

- Filter kategori, sumber jawaban, rentang tanggal, dan pencarian teks.
- Daftar hanya menampilkan `username`; detail menampilkan `full_name` dan `username`; jangan tampilkan email, telepon, kontak tiket, token, atau data sensitif lain.
- `reporter_id` NULL ditampilkan sebagai "Pelapor dihapus".
- Read-only; tidak ada tombol edit/hapus isi Chat Log dan tanpa ekspor identitas.
- Tampilkan keterangan retensi 90 hari; jangan mengklaim cleanup berjalan sebelum job diimplementasikan.

**Aksesibilitas dan responsif:**

- Semua kontrol dapat dijangkau keyboard dan memiliki label.
- Panel chatbot dapat ditutup dengan Escape dan mengembalikan fokus ke tombol pembuka.
- Pada mobile, panel tidak boleh melebihi viewport dan input tetap terlihat saat keyboard muncul.
- Hormati `prefers-reduced-motion`; jangan menambah animasi yang tidak perlu.

## 5. Workflow tiket

Alur status resmi:

`Baru → Terverifikasi → Diproses → Selesai`

- Baru: laporan diterima.
- Terverifikasi: kategori telah diproses melalui rekomendasi model dan diverifikasi Admin.
- Diproses: penanganan teknisi berlangsung.
- Selesai: pekerjaan ditutup sesuai aturan aplikasi.

Detail transisi, siapa yang dapat memicu perubahan, dan syarat penutupan harus mengikuti PRD serta service/route aktual. Dokumen desain tidak boleh menciptakan transisi atau aktor baru.

## 6. Aturan data, konten, dan klaim

- Gedung: hanya Gedung FTII; lantai 1–4.
- Nama ruang: teks bebas, bukan dropdown daftar ruangan tetap.
- Kategori resmi: gunakan daftar K1–K7 yang sudah disahkan di PRD/backend; jangan menyalin daftar kategori mockup yang belum tervalidasi.
- Kode tiket: ikuti format yang sudah diimplementasikan; jangan menetapkan format baru dari mockup.
- Token pelacakan: token rahasia pengguna dibuat menggunakan `secrets.token_urlsafe(16)` (sekitar 22 karakter base64url, 128-bit entropi). Basis data PostgreSQL hanya menyimpan nilai hash SHA-256 (64 karakter heksadesimal). Verifikasi dilakukan dengan pencocokan hash *constant-time* via `hmac.compare_digest`.
- Jangan menampilkan email, nomor ekstensi, alamat helpdesk, nama pejabat, server/node, SLA, jam layanan, response-time, akurasi/F1-score, confidence, dataset size, atau klaim integrasi tanpa sumber yang sah.
- Chatbot hanya memakai kategori K1-K7. Jangan menampilkan kategori chatbot baru atau kategori mockup.
- Jangan menampilkan nama model, prompt sistem, skor kecocokan FAQ, API key, atau detail internal Gemini.
- Jangan menampilkan angka retensi selain 90 hari; jangan mengklaim pembersihan otomatis sudah berjalan sebelum diimplementasikan.
- Semua identitas dan angka pada mockup harus diberi label data ilustratif.

## 7. Aset dan implementasi

- Gunakan aset logo lokal `app/static/img/logo-uhamka.png` (nama/path diverifikasi tersedia di repo).
- Gunakan CSS, JavaScript, ikon, dan font lokal yang sudah tersedia atau disetujui proyek. Jangan menambahkan CDN sebagai dependensi runtime.
- Folder `docs/ui-ux-reference/stitch/` merupakan arsip artefak eksplorasi visual awal, bukan acuan teknis kanonis. Pengembang dilarang menggunakan utilitas Tailwind atau CDN eksternal dari folder tersebut.
- Jangan mengubah endpoint, model, skema database, autentikasi, RBAC, atau business logic hanya untuk menyesuaikan mockup.
- Jika desain tidak sesuai perilaku backend yang ada, tandai sebagai gap untuk keputusan; jangan diam-diam mengubah backend.

## 8. Checklist penerimaan desain

- [ ] Branding KlasiFas — FTII UHAMKA konsisten; satu logo resmi.
- [ ] Warna, tipografi, spacing, radius, sidebar dan topbar mengikuti token kanonis.
- [ ] Desktop dan mobile memiliki field serta business rules yang identik.
- [ ] Empat status resmi saja.
- [ ] Pelapor hanya dapat melacak dengan kode tiket + token valid.
- [ ] Kategori pilihan pelapor tidak dianggap kategori final.
- [ ] Admin dapat verifikasi/koreksi kategori dan mengelola penugasan sesuai hak akses.
- [ ] Audit Log hanya dapat dibaca Admin Sarpras.
- [ ] Chat Log hanya dapat dibaca Pelapor pemiliknya dan Admin Sarpras; Teknisi dan Pimpinan tidak memiliki menu atau akses.
- [ ] Widget chatbot memakai kategori K1-K7 dan tidak menampilkan kategori baru.
- [ ] Anonim melihat catatan riwayat tidak disimpan; Pelapor login melihat tautan Riwayat Chat.
- [ ] Kelola FAQ hanya tersedia untuk Admin Sarpras dan tidak menyediakan CRUD kategori resmi.
- [ ] Chat Log Admin read-only, daftar hanya username, detail full name+username, dan menampilkan keterangan retensi 90 hari.
- [ ] Batas 1000 pesan, 200/1000/500 FAQ, dan 1000/2000 Chat Log konsisten di UI dan server.
- [ ] Teknisi hanya melihat tiket penugasannya; kategori read-only.
- [ ] Pimpinan hanya melihat agregat anonim dan read-only.
- [ ] Tidak ada SLA, angka model, kontak, integrasi, atau SOP fiktif.
- [ ] Tidak ada menu, tautan, atau tombol placeholder.
- [ ] Reduced-motion dan keyboard focus tersedia.
- [ ] Prototipe Stitch tidak disalin mentah ke produksi.
