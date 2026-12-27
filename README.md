# BridgeCom

**Rancang Bangun Sistem Alat Penerjemah Bahasa Isyarat Berbasis IoT Untuk Mendukung Pembelajaran Inklusif**

BridgeCom adalah sistem penerjemah Bahasa Isyarat Indonesia (BISINDO) mandiri (*offline-first*) berbasis **Edge AI** dan **Internet of Things (IoT)** yang dirancang untuk berjalan pada **Raspberry Pi 4**. Sistem menangkap gestur tangan melalui kamera USB, mengekstraksi titik landmark menggunakan MediaPipe, mengklasifikasikan kosakata BISINDO dengan TensorFlow Lite, menyiarkan hasil terjemahan secara *real-time* melalui WebSocket, serta memberikan umpan balik audio lokal melalui *Active Buzzer* (GPIO 18).

---

## Fitur Utama

- **Penerjemahan BISINDO Real-Time (WebSocket):** Aliran video dan hasil teks terjemahan disiarkan serentak ke seluruh perangkat klien (laptop dosen dan ponsel mahasiswa) dalam jaringan lokal dengan latensi rendah dan mekanisme *auto-reconnect*.
- **Software-Based Smart Standby:** Menangguhkan inferensi AI secara otomatis apabila tidak ada tangan terdeteksi selama 60 detik (*idle timeout*) dan beralih ke *low-rate polling* dengan *wake latency* di bawah 1 detik untuk menekan suhu CPU Raspberry Pi 4.
- **Active Buzzer (GPIO 18 / Pin 12):** Umpan balik audio pendek non-blocking saat kata isyarat valid dikenali, dilengkapi kontrol *mute/unmute*, pengaturan durasi bunyi (50–1000 ms), proteksi anti-tumpuk, *Admin Lock*, serta indikator visual non-audio pada layar.
- **Telemetri Perangkat Keras Riil:** Pemantauan langsung suhu CPU, beban CPU, utilisasi RAM, status kamera USB, status model AI, status Smart Standby, dan *uptime* pada Dashboard Admin.
- **Basis Data SQLite Mode WAL:** Skema 4 entitas (`users`, `devices`, `gestures`, `activity_logs`) dengan konfigurasi *Write-Ahead Logging* untuk mencegah *database lock* pada penulisan konkuren, lengkap dengan ekspor CSV dan visualisasi frekuensi kata.
- **Panduan Katalog Gestur BISINDO:** Katalog kosakata beserta video contoh peragaan yang dikelola Admin dan dapat diakses langsung oleh pengguna tanpa login.

---

## Arsitektur & Struktur Proyek

```text
BridgeCom/
├── Backend/
│   ├── routers/
│   │   ├── admin.py          # Log aktivitas, statistik, telemetri riil, ekspor CSV
│   │   ├── auth.py           # Login Admin (JWT)
│   │   ├── buzzer.py         # Kontrol Active Buzzer GPIO 18 (User & Admin)
│   │   └── gestures.py       # Katalog panduan publik & CRUD Gestur Admin
│   ├── app.py                # Entrypoint FastAPI, AI processor, WebSocket /ws/video & /ws/result
│   ├── auth.py               # JWT & hashing bcrypt
│   ├── buzzer.py             # Driver GPIO 18 (gpiozero / RPi.GPIO) + fallback simulasi dev
│   ├── camera.py             # Latest-frame grabber thread, V4L2 MJPG, rotasi opsional
│   ├── database.py           # Konfigurasi SQLite WAL & migrasi skema otomatis
│   ├── gesture.py            # Ekstraksi MediaPipe (320x240) & inferensi TFLite
│   ├── models.py             # Model ORM SQLAlchemy (4 tabel ERD)
│   ├── schemas.py            # Validasi skema Pydantic
│   ├── state.py              # State runtime bersama & WebSocket Connection Manager
│   ├── telemetry.py          # Pembacaan suhu CPU, beban CPU, dan RAM (psutil / sysfs)
│   ├── create_admin.py       # Inisialisasi akun admin pertama & device default
│   ├── change_pass.py        # Utilitas ganti password via CLI
│   ├── requirements.txt
│   └── Dockerfile
├── Frontend/
│   ├── src/
│   │   ├── components/       # Icons.jsx, GestureGuideModal.jsx, ProtectedRoute.jsx, KioskLayout.jsx
│   │   ├── pages/            # LandingPage, AboutPage, TranslationPage, LoginAdmin, Admindashboard
│   │   ├── styles/           # Stylesheet terpisah per halaman
│   │   └── App.jsx
│   ├── eslint.config.js
│   ├── vite.config.js
│   ├── nginx.conf
│   ├── Dockerfile
│   └── Dockerfile.dev
├── .env.example
├── docker-compose.yml
└── README.md
```

---

## Kebutuhan Perangkat

### Perangkat Keras (Deployment)
- Raspberry Pi 4 Model B (RAM 4 GB) + sistem pendingin aktif (heatsink & kipas 5V)
- Kamera USB HD Webcam 720p (port USB 3.0)
- Modul *Active Buzzer* terhubung ke **GPIO 18 (Pin 12)** dan **GND (Pin 6)**
- Adaptor daya USB-C 5V 3.0A

### Perangkat Lunak
- Docker & Docker Compose (untuk pengembangan / deployment terkontainerisasi), atau
- Python 3.11+ dan Node.js 20+ (untuk deployment langsung pada Raspberry Pi OS)

---

## Konfigurasi & Menjalankan Sistem (Docker)

1. Salin template konfigurasi lingkungan:
   ```powershell
   Copy-Item .env.example .env
   ```
2. Sesuaikan variabel di `.env` bila diperlukan (`CAMERA_SOURCE`, `CAMERA_ROTATE`, `STANDBY_TIMEOUT_SECONDS`, `BUZZER_GPIO_PIN`, `BUZZER_DURATION_MS`, `JWT_SECRET_KEY`).
3. Build dan jalankan container:
   ```powershell
   docker compose up --build -d
   ```
4. Buat akun admin pertama (default: `admin` / `admin123`):
   ```powershell
   docker compose exec backend python create_admin.py
   ```
5. Akses aplikasi melalui peramban:
   - Frontend: `http://localhost:5173` (atau `http://localhost`)
   - Backend API & Swagger Docs: `http://localhost:8000/docs`

> Segera ganti password default menggunakan `docker compose exec backend python change_pass.py admin <password_baru>`.

---

## Daftar Endpoint Utama

### Publik & Real-Time
| Method / Protokol | Endpoint | Keterangan |
| :--- | :--- | :--- |
| `GET` | `/` | Status kesehatan API |
| `POST` | `/api/auth/login` | Autentikasi Admin (JWT Bearer) |
| `GET` | `/api/gestures` | Katalog panduan gestur BISINDO + video contoh |
| `GET` | `/api/gesture/available` | Daftar label kosakata aktif dari model AI |
| `GET` | `/api/buzzer/config` | Status konfigurasi Active Buzzer |
| `POST` | `/api/buzzer/mute` | Toggle mute/unmute cepat oleh pengguna (jika tidak dikunci Admin) |
| `WS` | `/ws/video` | Aliran pratinjau video MJPEG (binary) |
| `WS` | `/ws/result` | Siaran hasil terjemahan, status tangan, Smart Standby, dan peringatan |

### Administrator (Memerlukan Header `Authorization: Bearer <token>`)
| Method | Endpoint | Keterangan |
| :--- | :--- | :--- |
| `GET` | `/api/admin/system-status` | Telemetri perangkat keras riil (suhu CPU, RAM, FPS, WAL, Smart Standby) |
| `GET` | `/api/admin/statistics` | Total gestur, uptime, kata unik, dan frekuensi kata teratas |
| `GET` | `/api/admin/activity-logs` | Daftar riwayat deteksi gestur |
| `DELETE` | `/api/admin/activity-logs/{id}` | Hapus satu entri log |
| `DELETE` | `/api/admin/activity-logs` | Kosongkan seluruh log aktivitas |
| `GET` | `/api/admin/export` | Ekspor riwayat log ke format CSV |
| `GET` / `POST` / `PUT` / `DELETE` | `/api/admin/gestures` | Manajemen katalog kosakata dan video panduan BISINDO |
| `POST` | `/api/admin/buzzer/config` | Pengaturan mute, durasi bunyi (50–1000 ms), dan *Admin Lock* |
| `POST` | `/api/admin/buzzer/test` | Tes bunyi *Active Buzzer* fisik |

---

## Tim Pengembang

- **Firli Hanifurahman** (3312401029) — Modul Efisiensi Komputasi Edge, Video Pipeline, WebSocket, Active Buzzer, Telemetri & Dashboard Admin.
- **Marsel Vicentius Paltakma Naibaho** (3312401005) — Modul Klasifikasi Bahasa Isyarat BISINDO & Optimasi Inferensi AI.

Program Studi Teknik Informatika, Politeknik Negeri Batam.
