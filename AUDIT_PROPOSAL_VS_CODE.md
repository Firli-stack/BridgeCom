# Audit Kesesuaian Revisi Proposal Proyek Akhir vs Kode Aktual (BridgeCom)

- **Judul Proyek:** Rancang Bangun Sistem Alat Penerjemah Bahasa Isyarat Berbasis IoT Untuk Mendukung Pembelajaran Inklusif
- **Penanggung Jawab Laporan (RM 1–3):** Firli Hanifurahman (`3312401029`)
- **Rekan Kolaborasi (Modul AI):** Marsel Vicentius Paltakma Naibaho (`3312401005`)
- **Tanggal Audit:** 27 Desember 2026
- **Tujuan Dokumen:** Memetakan fitur dari revisi proposal yang belum diimplementasikan, bug pada fitur yang sudah ada, serta checklist verifikasi menuju pengujian (*Test Cases* Lampiran C).

---

## Ringkasan Eksekutif

| Area | Status Saat Ini | Catatan Utama |
| :--- | :---: | :--- |
| **RM 1 — Smart Standby & Active Buzzer (Firli)** | 🔴 Belum Diimplementasikan | Belum ada idle timeout 60 detik, low-rate polling, driver GPIO 18 buzzer, kontrol toggle/mute/durasi, maupun indikator visual. |
| **RM 2 — WebSocket Real-Time & UI User (Firli)** | 🟡 Parsial (Ada Bug) | WebSocket `/ws/video` & `/ws/result` sudah berjalan, tetapi punya bug multi-client, belum ada auto-reconnect, indikator status WS, notifikasi error kamera/gestur, maupun rangkaian kata. |
| **RM 3 — Telemetri Riil, SQLite WAL & Dashboard Admin (Firli)** | 🟡 Parsial (Ada Bug) | Login JWT, tabel log, hapus log, export CSV, dan CRUD gesture sudah ada, tetapi telemetri CPU/RAM/kamera masih hardcoded/dummy, SQLite belum mode WAL, ERD belum lengkap (`devices`), dan UI dashboard punya bug remount tiap 5 detik. |
| **Modul AI — Dual-Stream, 25 Kata, TFLite INT8, Anti-Spam (Marsel)** | 🔴 Masih Versi Baseline PBL | Masih single-stream `640×480`, baru 10 kata, model masih `siformer` (Float32 Pose+Hand 108 fitur), threshold masih `0.60`, dan belum ada buffer flush + cooldown 1 detik. |

---

## 1. Fitur Revisi Proposal yang BELUM Diaplikasikan

### A. Porsi Firli Hanifurahman (RM 1–3 & Tujuan 1–3 — Prioritas Utama)

#### 1. Mode Siaga Cerdas / *Software-Based Smart Standby* (`FR-04`, `NFR-09`, `TC-STB-01`–`03`)
- **Status:** `[ ]` Belum Ada
- **Target di Proposal:**
  - Memantau keberadaan landmark tangan secara berkelanjutan.
  - Jika tidak ada tangan terdeteksi selama **60 detik** (*idle timeout*), sistem menangguhkan inferensi model klasifikasi (LSTM/TFLite) dan beralih ke mode `smart standby`.
  - Kamera tetap aktif dalam mode *low-rate polling* untuk mendeteksi kondisi *wake-up* saat tangan muncul kembali.
  - *Wake latency* `< 1 detik`, dan perbedaan suhu/CPU antara aktif vs standby terdokumentasi.
- **Kondisi Kode Saat Ini:**
  - `Backend/app.py` (`ai_processor`, baris 168–212) dan `Backend/gesture.py` (`detect_hand`, baris 202–272) terus menjalankan deteksi & inferensi tanpa henti selama ada klien WebSocket terhubung.
- **Checklist Implementasi:**
  - [ ] Tambahkan pelacakan `last_hand_detected_ts` dan state `ACTIVE` / `STANDBY` di backend.
  - [ ] Atur konfigurasi `IDLE_TIMEOUT_SECONDS = 60` (bisa diubah via `.env` untuk testing).
  - [ ] Saat `STANDBY`: hentikan inferensi TFLite, turunkan frekuensi polling MediaPipe (misal 1–2 FPS) hanya untuk mendeteksi kemunculan tangan (*wake-up*).
  - [ ] Catat dan kirim *wake latency* & status `standby` ke telemetri/UI.

#### 2. Umpan Balik Audio *Active Buzzer* GPIO 18 + Aksesibilitas (`FR-07`, `Tabel 16`, `TC-BUZ-01`–`03`)
- **Status:** `[ ]` Belum Ada
- **Target di Proposal:**
  - Aktuator *active buzzer* pada **GPIO 18 (Pin 12)** dan **GND (Pin 6)** berbunyi pendek saat sistem siap dan saat kata isyarat valid dikenali.
  - Dilengkapi kontrol **toggle / mute** di antarmuka pengguna dan admin.
  - Dilengkapi **pengaturan durasi bunyi** pendek dan proteksi agar bunyi tidak bertumpuk (*non-overlapping*).
  - Dilengkapi **indikator visual non-audio** di layar saat deteksi berhasil agar tetap aksesibel saat di-mute di ruang kelas.
- **Kondisi Kode Saat Ini:**
  - Belum ada modul GPIO (`gpiozero` / `RPi.GPIO`) maupun mode simulasi/mock untuk lingkungan dev (Windows/Docker).
  - Belum ada endpoint API pengaturan buzzer maupun kontrol UI di `TranslationPage.jsx` dan `Admindashboard.jsx`.
- **Checklist Implementasi:**
  - [ ] Buat modul `Backend/buzzer.py` (kontrol GPIO 18 di Raspberry Pi + otomatis fallback ke mode simulasi/log di non-RPi agar tidak crash di Windows/Docker).
  - [ ] Tambahkan lock/cooldown non-blocking (`threading`/`asyncio`) agar bunyi buzzer tidak saling bertumpuk.
  - [ ] Buat REST/WebSocket endpoint untuk `GET/POST /api/buzzer/config` (`muted: bool`, `duration_ms: int`) dan `POST /api/buzzer/test`.
  - [ ] Tambahkan tombol toggle/mute + pengaturan durasi di `TranslationPage.jsx` dan `Admindashboard.jsx`.
  - [ ] Tambahkan indikator visual (badge/flash konfirmasi) di `TranslationPage.jsx` yang tetap aktif meski buzzer di-mute.

#### 3. Telemetri Perangkat Keras Riil (`FR-10`, `UC-05`, `TC-TEL-01`)
- **Status:** `[ ]` Belum Ada (Masih Dummy / Hardcoded)
- **Target di Proposal:**
  - Menampilkan data fisik riil Raspberry Pi 4 pada dashboard admin: **suhu prosesor CPU (°C)**, **utilisasi RAM (%)**, **status kamera USB riil**, dan **uptime sistem**.
  - Menampilkan indikator `"Perangkat Terputus / Data Tidak Tersedia"` apabila data telemetri gagal diterima.
- **Kondisi Kode Saat Ini:**
  - `Backend/app.py` (baris 698–717):
    - `device_connected=True` di-hardcode.
    - `camera_online` hanya mengecek `_active_video_clients > 0`, bukan kondisi riil kamera (`camera._cap.isOpened()`).
    - Belum membaca suhu CPU maupun RAM (`psutil` belum ada di `Backend/requirements.txt`).
  - `Frontend/src/pages/Admindashboard.jsx` (baris 700–720): status `Model AI: Aktif` dan `Database: Terkoneksi` masih teks statis.
- **Checklist Implementasi:**
  - [ ] Tambahkan `psutil` ke `Backend/requirements.txt`.
  - [ ] Baca suhu CPU riil (`/sys/class/thermal/thermal_zone0/temp` atau `psutil.sensors_temperatures()`), penggunaan RAM (`psutil.virtual_memory()`), beban CPU (`psutil.cpu_percent()`), status kamera riil, status `MODEL_LOADED`, status DB, dan status `smart_standby`.
  - [ ] Tampilkan kartu/widget **Suhu CPU**, **Utilisasi RAM**, **Mode Sistem (Aktif/Standby)**, dan **Status Kamera Riil** di `Admindashboard.jsx`.
  - [ ] Tampilkan status `"Perangkat Terputus / Data Tidak Tersedia"` jika polling ke backend gagal.

#### 4. Basis Data SQLite Mode WAL & Skema ERD 4 Tabel (`Sub-bab 3.2.6`, `Gambar 6`, `TC-WAL-01`)
- **Status:** `[ ]` Parsial
- **Target di Proposal:**
  - SQLite berjalan dengan mode **WAL (*Write-Ahead Logging*)** untuk mencegah *database lock* saat penulisan konkuren.
  - 4 entitas berelasi sesuai ERD Gambar 6:
    1. `users` (`id_admin [PK]`, `username`, `password`, `created_at`)
    2. `devices` (`id_device [PK]`, `id_admin [FK]`, `nama_device`, `status_device`, `status_sistem`, `created_at`)
    3. `gestures` (`id_gesture [PK]`, `gesture_name`, `label_model`, `video_filename`, `created_at`, `updated_at`)
    4. `activity_logs` (`id_log [PK]`, `id_device [FK]`, `id_gesture [FK]`, `timestamp`, `gesture_text`, `confidence`)
- **Kondisi Kode Saat Ini:**
  - `Backend/database.py`: belum mengaktifkan `PRAGMA journal_mode=WAL;`, `PRAGMA foreign_keys=ON;`, dan `PRAGMA busy_timeout=5000;`.
  - `Backend/models.py`: baru ada 3 tabel (`users`, `activity_logs`, `gestures`). Tabel `devices`, foreign key (`id_device`, `id_gesture`, `id_admin`), dan kolom `label_model` belum ada.
- **Checklist Implementasi:**
  - [ ] Aktifkan SQLite event listener di `Backend/database.py` untuk set `PRAGMA journal_mode=WAL`, `PRAGMA synchronous=NORMAL`, `PRAGMA foreign_keys=ON`, dan `PRAGMA busy_timeout=5000`.
  - [ ] Tambahkan model `Device` dan relasi FK pada `Backend/models.py` (sesuaikan migrasi/seed data device default agar backward-compatible).
  - [ ] Tambahkan pengujian penulisan konkuren untuk memverifikasi `TC-WAL-01`.

#### 5. Komunikasi WebSocket Tangguh, Notifikasi Peringatan, & UI Translation Page (`FR-08`, `FR-09`, `UC-01`–`03`, `Gambar 10`, `TC-WS-01`)
- **Status:** `[ ]` Parsial
- **Target di Proposal:**
  - Indikator visual status konektivitas WebSocket (`Terhubung / Terputus`).
  - Mekanisme **auto-reconnect** saat koneksi WebSocket terputus + notifikasi saat gagal.
  - Notifikasi peringatan di antarmuka web jika:
    - Kamera tidak tersedia / gagal diakses (`"Kamera tidak tersedia / gagal diakses"`).
    - Tangan tidak terdeteksi (`"Tangan tidak terdeteksi"`).
    - Gestur tidak dikenali / confidence `< 80%` (`"Gestur tidak dikenali"`).
  - Panel **Hasil Rangkaian Kata** + tombol **Reset** sesuai Wireframe Gambar 10.
- **Kondisi Kode Saat Ini:**
  - `Frontend/src/pages/TranslationPage.jsx` hanya menampilkan 1 kata terakhir (`currentWord`), tidak punya tombol Reset, tidak punya status koneksi WS, tidak punya auto-reconnect, dan tidak punya notifikasi error kamera/gestur.
- **Checklist Implementasi:**
  - [ ] Tambahkan event status di `/ws/result` (misal `camera_error`, `hand_detected`, `standby_mode`, `low_confidence`, `gesture_detected`).
  - [ ] Implementasikan auto-reconnect dengan exponential backoff + indikator status WebSocket di `TranslationPage.jsx`.
  - [ ] Tambahkan panel **Hasil Rangkaian Kata** + tombol **Reset** sesuai Gambar 10.
  - [ ] Tambahkan banner/toast peringatan kamera gagal, tangan tidak terdeteksi, dan gestur tidak dikenali.

#### 6. Kelengkapan Dashboard Admin (`FR-11`, `FR-12`, `UC-06`, `UC-08`, `Gambar 12`)
- **Status:** `[ ]` Parsial
- **Target di Proposal:**
  - Tabel Log Aktivitas menampilkan: **Waktu (timestamp)**, **Aktivitas (gesture_text)**, **Confidence (%)**, dan **Aksi**.
  - Halaman/panel **Statistik Penggunaan** menyajikan visualisasi grafik frekuensi kata yang sering digunakan (bukan cuma angka total), dengan pesan `"Data analitik belum mencukupi"` bila kosong.
  - Dialog konfirmasi saat klik **"Hapus Semua"** log (saat ini masih tombol klik dua kali tanpa modal konfirmasi).
- **Checklist Implementasi:**
  - [ ] Tambahkan kolom `Confidence (%)` di tabel Log Aktivitas `Admindashboard.jsx`.
  - [ ] Tambahkan endpoint agregasi frekuensi kata (top gestures) dan tampilkan grafik/chart di Dashboard Admin.
  - [ ] Buat modal konfirmasi untuk `Hapus Semua Log` sesuai `UC-07`.

---

### B. Porsi Marsel Vicentius Paltakma Naibaho (Modul AI — Kolaborasi)

#### 1. *Dual-Stream Visual Pipeline* (`FR-02`)
- **Status:** `[ ]` Belum Ada
- **Target:** Aliran tampilan web **HD 720p (`1280×720`)**, sedangkan salinan citra untuk komputasi MediaPipe diskalakan ke **`320×240` piksel**.
- **Kondisi Saat Ini:** `Backend/camera.py` (baris 46–47) masih *single-stream* `640×480` untuk tampilan maupun inferensi.

#### 2. Perluasan 25 Kosakata Dasar BISINDO + Model LSTM TFLite INT8 (`FR-03`, `FR-05`, `FR-13`, `Sub-bab 3.2.8`)
- **Status:** `[ ]` Belum Sesuai Revisi
- **Target 25 Kata di Proposal:**
  > `Air`, `Belajar`, `Cari`, `Hari`, `Ingat`, `Lagi`, `Maaf`, `Makan`, `Saya`, `Terima kasih`, `Tuli`, `Apa`, `Siapa`, `Kapan`, `Di mana`, `Mengapa`, `Bagaimana`, `Dengar`, `Berangkat`, `Datang`, `Teman`, `Rumah`, `Pagi`, `Siang`, `Malam`
- **Kondisi Saat Ini (`Backend/bisindo_labels.json`):**
  - Baru **10 kata**: `Air`, `Belajar`, `Maaf`, `Makan`, `Saya`, `Terima kasih`, `Apa`, `Teman`, `Rumah`, `Pagi`.
  - **15 kata yang belum ada:** `Cari`, `Hari`, `Ingat`, `Lagi`, `Tuli`, `Siapa`, `Kapan`, `Di mana`, `Mengapa`, `Bagaimana`, `Dengar`, `Berangkat`, `Datang`, `Siang`, `Malam`.
- **Ketidaksesuaian Arsitektur:**
  - `Backend/gesture.py` masih memakai model `bisindo_gesture_siformer.tflite` (Float32, Pose + Hand Landmarker, 108 fitur), sedangkan proposal menetapkan **MediaPipe Hands 21 landmark (63 fitur: `21×3`)** + **LSTM (`64 → Dropout 0.2 → 32 → Dense 32 → Dense 25`)** terkuantisasi **TFLite INT8**.
  - `Backend/train.py` juga belum sinkron (masih MediaPipe Holistic 258 fitur, 10 kata yang berbeda daftarnya dari `bisindo_labels.json`, output `.h5` tanpa konversi TFLite INT8 dan tanpa *subject-independent split* berdasarkan Signer ID).

#### 3. Validasi Deteksi ≥ 80% & *State Transition* Anti-Spam (`FR-06`, `Sub-bab 3.2.8 poin 5`)
- **Status:** `[ ]` Belum Ada
- **Target:** `CONF_THRESHOLD = 0.80`, langsung `buffer.clear()` setelah deteksi valid (*buffer flush*), dan *cooldown state* **1,0 detik** sebelum deteksi berikutnya.
- **Kondisi Saat Ini (`Backend/gesture.py`, baris 69 & 183–200):** `CONF_THRESHOLD` masih `0.60`, buffer tidak pernah dikosongkan, dan belum ada cooldown 1 detik.

---

## 2. Daftar Bug pada Fitur yang Sudah Ada

### 🔴 Bug Kritis (Harus Segera Diperbaiki)

| # | Lokasi File & Baris | Deskripsi Bug | Dampak | Solusi |
| :-: | :--- | :--- | :--- | :--- |
| 1 | `Backend/app.py` (L835–860) | `_last_sent_gloss` bersifat **global** di endpoint `/ws/result`, bukan per-koneksi klien. | Jika 2 perangkat (mis. laptop dosen & HP mahasiswa) membuka `/translation` bersamaan, hanya 1 klien yang menerima teks terjemahan. Selain itu, kata yang sama 2× berturut-turut diabaikan. | Gunakan *connection manager* (broadcast event berbasis ID/timestamp unik) atau state `last_sent_ts` lokal per koneksi WebSocket. |
| 2 | `Backend/app.py` (L196–212) | `_st.result_gloss` di `gesture.py` tidak pernah di-reset setelah dibaca, sementara `ai_processor` jalan tiap `0.05s`. | `mqtt_manager.publish_gesture()` (dan nanti buzzer jika ditaruh di tempat yang sama) akan **spam ~20×/detik** terus-menerus setelah 1 gestur terdeteksi! | Emit event deteksi satu kali (*consume-once* / event queue) saat transisi valid, bukan polling nilai statis `_st.result_gloss`. |
| 3 | `Backend/gesture.py` (L211–255) | MediaPipe dijalankan tiap `frame_count % 3 == 0`, tetapi `_st.buffer.append(kp)` dipanggil **setiap frame**. | 2 dari 3 frame di buffer 30-frame adalah **duplikat landmark yang identik**, dan saat tangan tidak ada tetap mendorong vektor nol ke buffer sehingga merusak prediksi model. | Hanya tambahkan ke `buffer` saat frame baru benar-benar diproses MediaPipe dan tangan terdeteksi (atau reset buffer jika tangan hilang). |
| 4 | `Frontend/src/pages/Admindashboard.jsx` (L417 & L724) | Komponen `DashboardPage` dan `GesturePage` didefinisikan **di dalam** tubuh fungsi `Admindashboard`. | Setiap 5 detik saat `setInterval` memanggil `setLogs`/`setStats`, React meng-unmount & me-remount ulang seluruh halaman → scroll tabel mental ke atas dan `<video>` di *Daftar Gesture* berhenti/ke-reset tiap 5 detik. | Pindahkan `DashboardPage` dan `GesturePage` ke luar fungsi `Admindashboard` (atau render sebagai JSX biasa, bukan sub-komponen inline). |
| 5 | `Backend/app.py` (L367–389 & L485–507) | `raise HTTPException(413, ...)` berada di dalam blok `try ... except Exception as e:`. | Upload video > 20 MB ketangkap oleh `except Exception` dan berubah menjadi error **500 Internal Server Error**, bukan `413 Payload Too Large`. | Tambahkan `except HTTPException: raise` sebelum `except Exception as e:`. |

### 🟠 Bug Sedang / Fungsional & UX

| # | Lokasi File & Baris | Deskripsi Bug | Dampak | Solusi |
| :-: | :--- | :--- | :--- | :--- |
| 6 | `Frontend/src/pages/TranslationPage.jsx` (L38–39, L64–65) | URL WebSocket di-hardcode `ws://${window.location.hostname}:8000/ws/...`. | Mem-bypass proxy `/ws` pada `vite.config.js` dan `nginx.conf`; akan gagal konek jika diakses via port 80/HTTPS atau jaringan dengan firewall port 8000. | Gunakan `const wsProto = window.location.protocol === "https:" ? "wss" : "ws";` lalu `${wsProto}://${window.location.host}/ws/...`. |
| 7 | `Frontend/src/pages/TranslationPage.jsx` (L43–59) | `isCameraLoading` langsung diset `false` di `wsVideo.onopen` sebelum frame pertama masuk; tidak ada `img.onerror` untuk `URL.revokeObjectURL`. | Jika kamera gagal dibuka, layar jadi hitam kosong tanpa loading & tanpa pesan error; potensi memory leak object URL jika frame korup. | Set `isCameraLoading(false)` saat frame pertama berhasil di-render; tambahkan `img.onerror = () => URL.revokeObjectURL(url)`. |
| 8 | `Backend/app.py` (L728–756) | Export CSV disusun manual dengan f-string (`f"{log.id},{timestamp},..."`). | Jika teks gestur mengandung koma/tanda kutip atau `confidence` bernilai `None`, format file CSV rusak. | Gunakan modul standar Python `csv.writer` + `io.StringIO`. |
| 9 | `Frontend/src/pages/Admindashboard.jsx` (L1687–1694) | Kurung kurawal tutup `}` berlebih pada akhir block `@media` CSS. | Rule `.gesture-page-actions` keluar dari media query yang dimaksud (CSS syntax error). | Hapus kurung tutup `}` ekstra pada baris 1687. |
| 10 | `Frontend/src/pages/LoginAdmin.jsx` (L70–89) | Tidak mengosongkan form saat login salah; langsung `await response.json()` tanpa cek tipe konten. | Tidak sesuai `UC-04` (form seharusnya dikosongkan saat salah); jika backend mati/502 HTML, tampil pesan teknis `Unexpected token '<'` alih-alih pesan gagal koneksi server. | Kosongkan `password` (atau `username` & `password`) saat kredensial salah; bungkus parsing JSON dengan pengecekan `content-type` & pesan error ramah pengguna. |
| 11 | `Backend/gesture.py` (L220–221, L272) | Pembacaan `_st.result_gloss` & `_st.result_conf` di akhir `detect_hand()` dilakukan di luar `_st.lock`. | Potensi race condition antara thread `_infer` dan main AI thread. | Baca kedua variabel selalu di dalam `with _st.lock:`. |

---

## 3. Catatan Ketidaksinkronan Arsitektur (Proposal vs Kode)

1. **MQTT Broker (`eclipse-mosquitto`, `Backend/mqtt_manager.py`, `mock_iot_sensor.py`)**
   - Di kode sekarang dan `docker-compose.yml`, masih ada layanan MQTT Broker serta kartu `"MQTT IoT Protocol"` di `Frontend/src/pages/LandingPage.jsx` (baris 171).
   - Di **revisi proposal terbaru**, MQTT sudah tidak menjadi bagian arsitektur — digantikan arsitektur mandiri lokal **WebSocket + REST API + GPIO 18 Active Buzzer + Software-Based Smart Standby**.
   - **Rekomendasi:** Putuskan apakah MQTT mau dihapus/dinonaktifkan dari `docker-compose.yml` & `LandingPage.jsx` agar 100% konsisten saat demo sidang.
2. **Komitmen *Offline-First* (`NFR-08`, Sub-bab 3.3)**
   - `LandingPage.jsx`, `LoginAdmin.jsx`, dan `Admindashboard.jsx` masih memuat font dari `https://fonts.googleapis.com` serta logo eksternal (`wikimedia.org`, `brandfetch.io`, dll.).
   - Jika dijalankan di jaringan lokal tertutup tanpa internet (*offline-first*), logo teknologi di Landing Page akan broken image dan font fallback ke default.
   - **Rekomendasi:** Unduh aset logo teknologi & font Poppins ke `Frontend/public/assets/` agar benar-benar 100% berjalan tanpa internet.
3. **Kunci Rahasia JWT (`Backend/auth.py`, baris 14)**
   - `SECRET_KEY` masih hardcoded `"bridgecom-secret-key-2026-change-in-production"`. Sebaiknya dibaca dari environment variable (`os.getenv("JWT_SECRET_KEY", ...)`).

---

## 4. Roadmap Implementasi & Checklist Pengujian (Lampiran C)

### Urutan Pengerjaan Disarankan (Fokus Porsi Firli + Fix Bug)

- **Tahap 1 — Stabilisasi Backend & Database (RM 3)**
  - [ ] Aktifkan SQLite mode WAL + `busy_timeout` + `foreign_keys` (`Backend/database.py`).
  - [ ] Lengkapi ERD 4 tabel (`devices` + FK) di `Backend/models.py`.
  - [ ] Tambahkan telemetri riil (`psutil`: suhu CPU, RAM, CPU%, uptime, status kamera fisik, status AI/DB).
  - [ ] Perbaiki bug WebSocket `/ws/result` multi-client, bug upload 413→500, dan bug export CSV.

- **Tahap 2 — Smart Standby & Active Buzzer (RM 1)**
  - [ ] Implementasikan `Backend/buzzer.py` (GPIO 18 + fallback mock + anti-overlap + konfigurasi mute & durasi).
  - [ ] Implementasikan logika *Smart Standby* (idle timeout 60 detik → *low-rate polling* → *wake-up* `< 1 detik` + logging metrik *wake latency*).

- **Tahap 3 — Perbaikan & Upgrade Frontend (RM 1, 2, 3)**
  - [ ] Perbaiki bug remount 5 detik & CSS error di `Admindashboard.jsx`.
  - [ ] Tambahkan widget **Suhu CPU**, **Utilisasi RAM**, **Status Standby**, kolom **Confidence (%)**, grafik **Statistik Frekuensi Kata**, dan modal konfirmasi hapus log di `Admindashboard.jsx`.
  - [ ] Upgrade `TranslationPage.jsx`: proxy URL WS, auto-reconnect, indikator status WS, tombol toggle/mute & durasi buzzer, indikator visual non-audio, panel rangkaian kata + Reset, serta notifikasi peringatan kamera/gestur.
  - [ ] Perbaiki `LoginAdmin.jsx` (reset form & error non-JSON) dan lokalkan aset offline-first di `LandingPage.jsx`.

- **Tahap 4 — Integrasi Modul AI Baru (Kolaborasi dengan Marsel)**
  - [ ] Integrasikan *Dual-Stream Pipeline* (`720p` web + `320×240` MediaPipe).
  - [ ] Ganti model ke LSTM TFLite INT8 (25 kata BISINDO, 21 landmark tangan).
  - [ ] Terapkan `CONF_THRESHOLD = 0.80`, *buffer flush*, dan *cooldown* 1,0 detik + perbaiki bug duplikat frame di buffer.

### Checklist Skenario Uji Lampiran C (*Test Cases*)

| ID Uji | Aspek | Status |
| :--- | :--- | :---: |
| `TC-BUZ-01` | Mute & toggle active buzzer + indikator visual tetap tampil | `[ ]` |
| `TC-BUZ-02` | Pengaturan durasi bunyi & tidak saling bertumpuk | `[ ]` |
| `TC-BUZ-03` | Verifikasi fisik GPIO 18 (Pin 12), GND (Pin 6), batas 3,3V & isolasi enclosure | `[ ]` |
| `TC-STB-01` | Idle timeout 60 detik tanpa tangan → masuk smart standby & low-rate polling | `[ ]` |
| `TC-STB-02` | Wake latency `< 1 detik` & dokumentasi missed gesture rate | `[ ]` |
| `TC-STB-03` | Perbandingan suhu CPU, beban CPU/RAM, dan daya antara idle/standby vs aktif | `[ ]` |
| `TC-WS-01` | Latensi WebSocket `< 2 detik` + uji auto-reconnect & notifikasi gagal | `[ ]` |
| `TC-WS-02` | Uji kompatibilitas & responsif di browser laptop dan ponsel | `[ ]` |
| `TC-TEL-01` | Akurasi telemetri suhu CPU, RAM, uptime vs output OS Raspberry Pi | `[ ]` |
| `TC-WAL-01` | Login admin, penulisan log konkuren tanpa lock (SQLite WAL), ekspor CSV, & hapus log | `[ ]` |
