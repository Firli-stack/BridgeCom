<div align="center">

# BridgeCom

**Rancang Bangun Sistem Alat Penerjemah Bahasa Isyarat BISINDO Berbasis Edge AI & IoT untuk Pembelajaran Inklusif**

[![Platform](https://img.shields.io/badge/Edge_Device-Raspberry_Pi_4-005DFF?style=flat-square)](https://www.raspberrypi.com/)
[![Backend](https://img.shields.io/badge/Backend-FastAPI_%2B_WebSocket-00BFFF?style=flat-square)](https://fastapi.tiangolo.com/)
[![Frontend](https://img.shields.io/badge/Frontend-React_%2B_Vite-38B6FF?style=flat-square)](https://react.dev/)
[![AI Model](https://img.shields.io/badge/Model-Conv1D--BiGRU_TFLite_25_Kata-005DFF?style=flat-square)](https://www.tensorflow.org/lite)
[![Deployment](https://img.shields.io/badge/Deployment-Docker_Offline--First-00BFFF?style=flat-square)](https://www.docker.com/)

</div>

---

## Ringkasan Proyek

**BridgeCom** adalah sistem penerjemah Bahasa Isyarat Indonesia (**BISINDO**) mandiri (*offline-first*) berbasis **Hybrid Edge AI** dan **Internet of Things (IoT)** yang beroperasi pada **Raspberry Pi 4** tanpa memerlukan koneksi internet. Sistem ini dirancang untuk menjembatani komunikasi *real-time* di ruang kelas antara mahasiswa disabilitas rungu/wicara dengan dosen dan peserta kelas melalui jaringan lokal (`http://bcom.local`).

---

## Arsitektur Sistem (Hybrid Edge Offline-First)

Untuk mengatasi keterbatasan komputasi CPU ARM Cortex-A72 pada ekstraksi *landmark* MediaPipe (`554 ms/frame` atau `1,8–3 FPS` pada mode CPU lokal), BridgeCom menerapkan arsitektur **Hybrid Edge Offline-First** di dalam jaringan lokal:

```mermaid
flowchart LR
    CAM["USB Webcam 720p<br/>(/dev/video0)"] --> RPI["Raspberry Pi 4 Edge Server<br/>(FastAPI + Docker)"]
    RPI -- "MJPEG 20 FPS (/ws/video)<br/>+ Aset Lokal MediaPipe" --> HOST["Klien Penyaji / Host<br/>(WebGL MediaPipe 108 Fitur)"]
    HOST -- "Keypoints 108-float<br/>(/ws/result)" --> RPI
    RPI --> TFLITE["TFLite Conv1D-BiGRU<br/>(25 Kata, ~1.91 ms)"]
    TFLITE --> BUZ["Active Buzzer<br/>Pin 12 (GPIO 18)"]
    TFLITE --> DB["SQLite Mode WAL<br/>(4 Tabel ERD)"]
    TFLITE -- "Broadcast Terjemahan<br/>(/ws/result)" --> VIEWER["Klien Penonton / Viewer<br/>(Laptop Dosen & Ponsel)"]
```

- **Raspberry Pi 4 (Edge Server):** Menangkap video kamera USB 20 FPS, menyajikan aset lokal MediaPipe (`/mediapipe/wasm/` & `/mp_models/`) tanpa internet, menjalankan inferensi model **TFLite `Conv1D-BiGRU`** (`401,5 KB`), mengontrol **Active Buzzer Pin 12 (GPIO 18)**, mengelola **Smart Standby (60 detik)**, serta menyimpan log pada **SQLite WAL**.
- **Peramban Klien (Auto-Host & Mode Penonton):** Klien pertama yang terhubung otomatis menjadi **Penyaji (Host)** yang mengekstraksi 108 fitur *landmark* via akselerasi WebGL GPU dan mengirimkannya ke server, sedangkan perangkat lain otomatis masuk ke **Mode Penonton (Viewer)** untuk melihat video serta hasil terjemahan secara serentak tanpa duplikasi komputasi.

---

## Fitur Utama

- **Penerjemahan BISINDO 25 Kata Real-Time:** Menggunakan model **Conv1D-BiGRU** (input `30 x 108` fitur Pose *upper-body* + 2 tangan, `label_smoothing=0.1`, kalibrasi ambang batas `CONF_THRESHOLD=0.55`) dengan mekanisme *anti-spam state transition* dan peringatan non-intrusif.
- **Multi-User Ruang Kelas (Auto-Host & Viewer):** Pemisahan peran otomatis antara Penyaji dan Penonton, lengkap dengan promosi peran otomatis (`role_changed`) apabila Penyaji meninggalkan sesi.
- **Software-Based Smart Standby (60 Detik):** Memasuki mode siaga otomatis setelah 60 detik tanpa deteksi tangan dan aktif kembali dengan *wake latency* sekitar `25 ms` untuk menjaga stabilitas suhu Raspberry Pi 4.
- **Active Buzzer Fisik — Pin 12 (GPIO 18):** Umpan balik audio non-blocking saat kata isyarat valid dikenali serta 2 kali bunyi otomatis (*startup beep*) saat sistem siap beroperasi, dilengkapi kontrol *mute/unmute*, durasi bunyi (`50–1000 ms`), dan *Admin Lock*.
- **Telemetri Perangkat Keras & Dashboard Admin (JWT):** Pemantauan langsung suhu CPU, beban CPU, memori RAM, FPS, status Smart Standby, manajemen katalog video panduan BISINDO, log aktivitas SQLite WAL, dan ekspor CSV.

---

## Hasil Pengujian & Benchmark Aktual (Raspberry Pi 4)

Seluruh metrik berikut diukur secara langsung pada perangkat keras Raspberry Pi 4 Model B:

| Kategori Pengujian | Metrik | Hasil Terukur | Target / Keterangan |
| :--- | :--- | :--- | :--- |
| **Performa Video & Tracking** | Laju Bingkai (*Hybrid Edge*) | **19–20 FPS** | Lancar tanpa penumpukan jeda (*frame-dropper*) |
| **Latensi Backend (20 Percobaan)** | WebSocket + Inferensi TFLite | **2,78 ms** (min `2,62 ms`, maks `3,06 ms`) | Lulus NFR-01 (`< 2.000 ms`), XNNPACK delegate |
| **Smart Standby** | *Idle Timeout* & *Wake Latency* | **60 detik** / **~25 ms** | Lulus NFR-09 (`< 1.000 ms`) |
| **Stabilitas Termal (30 Menit Idle)** | Suhu CPU & Beban CPU | **35,50°C** (`34,0–37,4°C`), CPU load `0,00` | Stabil tanpa *thermal throttling*, RAM `2936–2949 MB` |
| **Akurasi Model AI (25 Kata)** | 5-Fold LOSO (*Signer-Independent*) | **90,62%** (Macro F1 `0,91`) | Stratified 80/20: **98,00%**, ukuran `401,5 KB` |

---

## Perangkat Keras & Pinout Aktual

| Komponen | Koneksi pada Raspberry Pi 4 | Keterangan |
| :--- | :--- | :--- |
| **Raspberry Pi 4 Model B** | RAM 4 GB, Raspberry Pi OS 64-bit | Hostname `BCOM` (`bcom.local`) |
| **USB Webcam HD 720p** | Port USB 3.0 (Biru) | Terdeteksi sebagai `/dev/video0` |
| **Cooling Fan 5V** | **Pin 4** (`5V`) dan **Pin 6** (`GND`) | Pendingin aktif kontinu |
| **Active Buzzer (2-Pin)** | **Pin 12** (`GPIO 18`) dan **Pin 9** (`GND`) | Driver `gpiozero==2.0.1` via `/dev/gpiochip0` |
| **Catu Daya** | USB-C 5V / 3.0A | Disarankan adaptor resmi untuk mencegah *under-voltage* |

---

## Struktur Proyek

```text
BridgeCom/
├── Backend/
│   ├── routers/
│   │   ├── admin.py                    # Log aktivitas, statistik, telemetri riil, ekspor CSV
│   │   ├── auth.py                     # Autentikasi Admin (JWT)
│   │   ├── buzzer.py                   # Kontrol Active Buzzer Pin 12 (GPIO 18)
│   │   └── gestures.py                 # Katalog panduan publik & CRUD Gestur Admin
│   ├── app.py                          # Entrypoint FastAPI, WebSocket /ws/video & /ws/result
│   ├── auth.py                         # JWT & hashing bcrypt
│   ├── buzzer.py                       # Driver GPIO 18 (gpiozero) + startup beep + fallback simulasi
│   ├── camera.py                       # Thread-safe OpenCV latest-frame grabber (V4L2 MJPG)
│   ├── database.py                     # SQLite WAL & migrasi skema otomatis
│   ├── gesture.py                      # Pipeline Hybrid keypoints & inferensi TFLite Conv1D-BiGRU
│   ├── models.py                       # ORM SQLAlchemy (users, devices, gestures, activity_logs)
│   ├── schemas.py                      # Skema validasi Pydantic
│   ├── state.py                        # Runtime state bersama & Auto-Host/Viewer WebSocket manager
│   ├── telemetry.py                    # Pembacaan suhu CPU, load average, dan RAM
│   ├── bisindo_gesture_siformer.tflite # Model TFLite Conv1D-BiGRU 25 kata (401,5 KB)
│   ├── bisindo_labels.json             # Pemetaan 25 kelas kosakata BISINDO
│   └── Dockerfile
├── Frontend/
│   ├── public/
│   │   ├── mediapipe/wasm/             # Aset lokal offline MediaPipe WASM
│   │   └── mp_models/                  # Model lokal hand_landmarker & pose_landmarker
│   ├── src/
│   │   ├── components/                 # Icons.jsx, GestureGuideModal.jsx, ProtectedRoute.jsx, KioskLayout.jsx
│   │   ├── pages/                      # LandingPage, AboutPage, TranslationPage, LoginAdmin, Admindashboard
│   │   ├── styles/                     # Stylesheet modular ter-scope per halaman
│   │   └── App.jsx
│   ├── nginx.conf
│   ├── Dockerfile
│   └── Dockerfile.dev
├── ml/                                 # Skrip pelatihan, evaluasi 5-Fold LOSO, & confusion matrix
├── docs/                               # Dokumentasi arsitektur tambahan
├── docker-compose.yml                  # Konfigurasi pengembangan lokal
├── docker-compose.rpi.yml              # Konfigurasi deployment Raspberry Pi 4 (auto-start & hardware)
├── .env.example
└── README.md
```

---

## Panduan Deployment

### 1. Deployment pada Raspberry Pi 4 (Produksi / Auto-Start)

```bash
cp .env.example .env
# Pastikan AI_MODE=hybrid, CAMERA_SOURCE=0, BUZZER_GPIO_PIN=18

docker compose -f docker-compose.yml -f docker-compose.rpi.yml up --build -d
docker compose -f docker-compose.yml -f docker-compose.rpi.yml exec backend python create_admin.py
```

Sistem otomatis menyala kembali setiap kali Raspberry Pi diberi daya (`restart: unless-stopped` + `systemctl enable docker`), ditandai dengan **2 kali bunyi beep** dari Active Buzzer, dan dapat diakses dari perangkat lain di jaringan lokal melalui:
- Aplikasi Web: `http://bcom.local` (atau `http://<IP-RASPBERRY-PI>`)
- Dokumentasi API: `http://bcom.local:8000/docs`

### 2. Pengembangan Lokal (Windows / Laptop)

```powershell
Copy-Item .env.example .env
docker compose up --build -d
docker compose exec backend python create_admin.py
```

- Frontend: `http://localhost:5173`
- Backend API: `http://localhost:8000/docs`

> Segera ubah kata sandi bawaan admin (`admin` / `admin123`) menggunakan:
> `docker compose exec backend python change_pass.py admin <password_baru>`

---

## Daftar Endpoint Utama

### Publik & Real-Time
| Method / Protokol | Endpoint | Keterangan |
| :--- | :--- | :--- |
| `GET` | `/` | Status kesehatan API |
| `POST` | `/api/auth/login` | Autentikasi Admin (JWT Bearer) |
| `GET` | `/api/gestures` | Katalog panduan gestur BISINDO dan video contoh |
| `GET` | `/api/gesture/available` | Daftar 25 kosakata aktif dari model AI |
| `GET` | `/api/buzzer/config` | Status konfigurasi Active Buzzer |
| `POST` | `/api/buzzer/mute` | Toggle *mute/unmute* cepat oleh pengguna |
| `WS` | `/ws/video` | Aliran pratinjau video MJPEG 20 FPS (binary) |
| `WS` | `/ws/result` | Pengiriman keypoints (Host) & siaran terjemahan, peran, Smart Standby |

### Administrator (`Authorization: Bearer <token>`)
| Method | Endpoint | Keterangan |
| :--- | :--- | :--- |
| `GET` | `/api/admin/system-status` | Telemetri perangkat keras riil (suhu CPU, RAM, FPS, WAL, Smart Standby) |
| `GET` | `/api/admin/statistics` | Total gestur, *uptime*, kata unik, dan frekuensi kata teratas |
| `GET` | `/api/admin/activity-logs` | Daftar riwayat deteksi gestur |
| `DELETE` | `/api/admin/activity-logs/{id}` | Hapus satu entri log |
| `DELETE` | `/api/admin/activity-logs` | Kosongkan seluruh log aktivitas |
| `GET` | `/api/admin/export` | Ekspor riwayat log ke format CSV |
| `GET` / `POST` / `PUT` / `DELETE` | `/api/admin/gestures` | Manajemen katalog kosakata dan video panduan BISINDO |
| `POST` | `/api/admin/buzzer/config` | Pengaturan *mute*, durasi bunyi (`50–1000 ms`), dan *Admin Lock* |
| `POST` | `/api/admin/buzzer/test` | Tes bunyi Active Buzzer fisik |

---

## Tim Pengembang

- **Firli Hanifurahman (3312401029)** — Arsitektur *Hybrid Edge Computing* Raspberry Pi 4, *Smart Standby*, *Active Buzzer* GPIO 18, Komunikasi WebSocket & Multi-User Kelas, Telemetri, *Dashboard Admin*, dan SQLite WAL.
- **Marsel Vicentius Paltakma Naibaho (3312401005)** — Dataset 25 Kata BISINDO, Ekstraksi 108 Fitur MediaPipe, Arsitektur Model **Conv1D-BiGRU**, Optimasi TFLite, Validasi 5-Fold LOSO, dan Kalibrasi *Anti-Spam State Transition*.

**Program Studi D3 Teknik Informatika — Politeknik Negeri Batam (2026)**
