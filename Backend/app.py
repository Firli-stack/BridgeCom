"""
app.py — Backend Utama BridgeCom (FastAPI + WebSocket Real-Time + Telemetri Riil + SQLite WAL)
Dioptimalkan untuk Raspberry Pi 4:
- Pre-encode JPEG sekali per frame untuk dibagikan ke seluruh klien /ws/video (hemat CPU).
- Broadcast event-driven ke seluruh klien /ws/result tanpa polling sibuk (minim latensi).
- Penulisan log SQLite WAL dilakukan di worker thread non-blocking.
"""
import asyncio
import csv
import io
import os
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Optional

import cv2
from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func
from sqlalchemy.orm import Session

import buzzer as buzzer_module
import camera
import database
import models
import schemas
import telemetry
from auth import (
    create_access_token,
    get_current_admin_user,
    verify_password,
)
from camera import get_frame
from gesture import (
    LABEL_MAP,
    detect_hand,
    detect_hand_standby_probe,
    get_ai_metrics,
    reset_detection_state,
)
from schemas import (
    ActivityLogResponse,
    BuzzerConfigResponse,
    BuzzerConfigUpdate,
    BuzzerMuteUpdate,
    GestureFrequencyItem,
    StatisticsResponse,
    SystemStatusResponse,
    Token,
    UserLogin,
)

# ==========================================================
# PATH & UPLOAD CONFIGURATION
# ==========================================================

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
VIDEO_DIR = UPLOAD_DIR / "gesture-videos"
VIDEO_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_EXTENSIONS = {".mp4", ".webm", ".mov", ".avi"}
ALLOWED_MIME = {
    "video/mp4",
    "video/webm",
    "video/quicktime",
    "video/x-msvideo",
}
MAX_VIDEO_SIZE = 20 * 1024 * 1024  # 20 MB

TARGET_STREAM_FPS = max(5, int(os.getenv("TARGET_STREAM_FPS", "18")))
JPEG_QUALITY = int(os.getenv("JPEG_QUALITY", "65"))
STANDBY_TIMEOUT_SECONDS = max(5, int(os.getenv("STANDBY_TIMEOUT_SECONDS", "60")))
STANDBY_POLL_INTERVAL = max(0.15, float(os.getenv("STANDBY_POLL_INTERVAL", "0.4")))
DEVICE_CODE = os.getenv("DEVICE_ID", "bridgecom-rpi4-01")
DEVICE_NAME = os.getenv("DEVICE_NAME", "Raspberry Pi 4 Edge Gateway")

# ==========================================================
# WEBSOCKET CONNECTION MANAGER (MULTI-CLIENT, LOW LATENCY)
# ==========================================================


class ResultConnectionManager:
    """Mengelola koneksi /ws/result agar semua klien menerima event secara paralel."""

    def __init__(self):
        self._connections: set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        async with self._lock:
            self._connections.add(websocket)

    async def disconnect(self, websocket: WebSocket):
        async with self._lock:
            self._connections.discard(websocket)

    async def broadcast(self, payload: dict):
        async with self._lock:
            targets = list(self._connections)
        if not targets:
            return

        dead: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)

        if dead:
            async with self._lock:
                for ws in dead:
                    self._connections.discard(ws)

    async def count(self) -> int:
        async with self._lock:
            return len(self._connections)


result_manager = ResultConnectionManager()

# ==========================================================
# GLOBAL STATE & THREADING
# ==========================================================

_latest_jpeg: Optional[bytes] = None
_latest_frame_seq: int = 0
_frame_condition = asyncio.Condition()

_active_video_clients: int = 0
_state_lock = asyncio.Lock()

_is_shutting_down = False
_start_time = datetime.now()
_device_db_id: Optional[int] = None

# Smart Standby state (FR-04 / NFR-09)
_system_mode: str = "idle"  # idle | active | standby
_last_hand_seen_ts: float = 0.0
_last_wake_latency_ms: Optional[float] = None


def _update_device_system_status(status_sistem: str):
    """Perbarui kolom status_sistem pada tabel devices secara sinkron di worker thread."""
    if _device_db_id is None:
        return
    db = database.SessionLocal()
    try:
        device = db.query(models.Device).filter(models.Device.id == _device_db_id).first()
        if device and device.status_sistem != status_sistem:
            device.status_sistem = status_sistem
            db.commit()
    except Exception as e:
        print(f"[DB] Gagal update status_sistem device: {e}")
    finally:
        db.close()


def _ensure_default_device() -> Optional[int]:
    """Pastikan record perangkat Raspberry Pi terdaftar di tabel devices."""
    db = database.SessionLocal()
    try:
        device = (
            db.query(models.Device)
            .filter(models.Device.device_code == DEVICE_CODE)
            .first()
        )
        if not device:
            admin = (
                db.query(models.User)
                .filter(models.User.is_admin.is_(True))
                .first()
            )
            device = models.Device(
                id_admin=admin.id if admin else None,
                device_code=DEVICE_CODE,
                nama_device=DEVICE_NAME,
                status_device="online",
                status_sistem="idle",
            )
            db.add(device)
            db.commit()
            db.refresh(device)
        else:
            device.status_device = "online"
            db.commit()
        return device.id
    except Exception as e:
        print(f"[DB] Gagal inisialisasi device default: {e}")
        return None
    finally:
        db.close()


def _save_activity_log(gloss: str, confidence: float):
    """Fungsi helper sinkron untuk menyimpan log ke SQLite WAL di worker thread."""
    db = database.SessionLocal()
    try:
        gesture_row = (
            db.query(models.Gesture)
            .filter(
                (models.Gesture.label_model == gloss)
                | (func.lower(models.Gesture.name) == gloss.lower())
            )
            .first()
        )
        log = models.ActivityLog(
            id_device=_device_db_id,
            id_gesture=gesture_row.id if gesture_row else None,
            gesture_text=gloss,
            confidence=float(confidence),
        )
        db.add(log)
        db.commit()
    except Exception as e:
        print(f"[Database Log Error] {e}")
    finally:
        db.close()


# ==========================================================
# LIFESPAN
# ==========================================================


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _is_shutting_down, _device_db_id

    database.Base.metadata.create_all(bind=database.engine)
    database.ensure_schema_migrations()
    _device_db_id = _ensure_default_device()

    # Konfirmasi singkat saat sistem siap digunakan (FR-07)
    buzzer_module.buzzer.beep(reason="system_ready")

    ai_task = asyncio.create_task(ai_processor())
    app.state.ai_task = ai_task

    yield

    _is_shutting_down = True
    print("\nStopping backend...")

    if hasattr(app.state, "ai_task") and not app.state.ai_task.done():
        app.state.ai_task.cancel()
        try:
            await asyncio.wait_for(app.state.ai_task, timeout=3)
        except (asyncio.CancelledError, asyncio.TimeoutError):
            pass

    camera.release_camera()
    buzzer_module.buzzer.cleanup()
    print("Backend stopped.")


# ==========================================================
# APP
# ==========================================================

app = FastAPI(
    title="BridgeCom API",
    version="2.0.0",
    lifespan=lifespan,
)

app.mount(
    "/api/gesture-videos",
    StaticFiles(directory=str(VIDEO_DIR)),
    name="gesture-videos",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==========================================================
# AI PROCESSOR (PRE-ENCODE JPEG & EVENT BROADCAST)
# ==========================================================


async def ai_processor():
    global _latest_jpeg, _latest_frame_seq, _is_shutting_down
    global _system_mode, _last_hand_seen_ts, _last_wake_latency_ms

    frame_budget = 1.0 / TARGET_STREAM_FPS
    last_camera_error_broadcast = 0.0
    last_hand_status: Optional[bool] = None
    last_low_conf_broadcast = 0.0
    last_standby_probe_ts = 0.0

    try:
        while not _is_shutting_down:
            if _active_video_clients <= 0:
                if camera.is_camera_open():
                    camera.release_camera()
                    reset_detection_state()
                if _system_mode != "idle":
                    _system_mode = "idle"
                    asyncio.create_task(asyncio.to_thread(_update_device_system_status, "idle"))
                last_hand_status = None
                await asyncio.sleep(0.1)
                continue

            loop_start = time.perf_counter()

            frame = await asyncio.to_thread(get_frame)
            if frame is None:
                now = time.time()
                err_msg = camera.get_camera_error()
                if err_msg and (now - last_camera_error_broadcast >= 3.0):
                    await result_manager.broadcast(
                        {
                            "type": "camera_error",
                            "message": err_msg,
                            "ts": now,
                        }
                    )
                    last_camera_error_broadcast = now
                await asyncio.sleep(0.1)
                continue

            now = time.time()
            if _system_mode == "idle":
                _system_mode = "active"
                _last_hand_seen_ts = now
                asyncio.create_task(asyncio.to_thread(_update_device_system_status, "active"))
                await result_manager.broadcast(
                    {
                        "type": "standby_status",
                        "mode": "active",
                        "idle_seconds": 0.0,
                        "wake_latency_ms": None,
                        "ts": now,
                    }
                )

            # ── MODE SMART STANDBY (AI Low-Rate Polling 0.4s, Preview Tetap Halus ~10 FPS) ──
            if _system_mode == "standby":
                hand_found = False
                if (now - last_standby_probe_ts) >= STANDBY_POLL_INTERVAL:
                    wake_probe_start = time.perf_counter()
                    last_standby_probe_ts = now
                    hand_found = await asyncio.to_thread(
                        detect_hand_standby_probe,
                        frame,
                    )

                    if hand_found:
                        # Wake-up segera ke inferensi penuh (< 1 detik sesuai NFR-09 / TC-STB-02)
                        processed_frame, new_event, meta = await asyncio.to_thread(
                            detect_hand,
                            frame,
                        )
                        wake_ms = round((time.perf_counter() - wake_probe_start) * 1000.0, 1)
                        _last_wake_latency_ms = wake_ms
                        _system_mode = "active"
                        _last_hand_seen_ts = time.time()
                        last_hand_status = True
                        asyncio.create_task(asyncio.to_thread(_update_device_system_status, "active"))

                        print(f"[standby] [WAKE] Tangan terdeteksi kembali! Wake latency: {wake_ms} ms")
                        await result_manager.broadcast(
                            {
                                "type": "standby_status",
                                "mode": "active",
                                "idle_seconds": 0.0,
                                "wake_latency_ms": wake_ms,
                                "ts": _last_hand_seen_ts,
                            }
                        )

                        success, encoded = await asyncio.to_thread(
                            cv2.imencode,
                            ".jpg",
                            processed_frame,
                            [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY],
                        )
                        if success:
                            jpeg_bytes = encoded.tobytes()
                            async with _frame_condition:
                                _latest_jpeg = jpeg_bytes
                                _latest_frame_seq += 1
                                _frame_condition.notify_all()
                        await asyncio.sleep(0.01)
                        continue

                # Preview tetap halus (~10 FPS) tanpa beban Pose/TFLite agar tidak terasa lag
                success, encoded = await asyncio.to_thread(
                    cv2.imencode,
                    ".jpg",
                    frame,
                    [cv2.IMWRITE_JPEG_QUALITY, 55],
                )
                if success:
                    jpeg_bytes = encoded.tobytes()
                    async with _frame_condition:
                        _latest_jpeg = jpeg_bytes
                        _latest_frame_seq += 1
                        _frame_condition.notify_all()

                elapsed = time.perf_counter() - loop_start
                await asyncio.sleep(max(0.01, 0.10 - elapsed))
                continue

            # ── MODE AKTIF (Inferensi Penuh) ──
            processed_frame, new_event, meta = await asyncio.to_thread(
                detect_hand,
                frame,
            )

            # Encode JPEG sekali saja untuk semua klien /ws/video (hemat CPU RPi 4)
            success, encoded = await asyncio.to_thread(
                cv2.imencode,
                ".jpg",
                processed_frame,
                [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY],
            )
            if success:
                jpeg_bytes = encoded.tobytes()
                async with _frame_condition:
                    _latest_jpeg = jpeg_bytes
                    _latest_frame_seq += 1
                    _frame_condition.notify_all()

            now = time.time()
            hand_now = bool(meta.get("hand_detected", False))

            if hand_now:
                _last_hand_seen_ts = now
            else:
                idle_elapsed = now - _last_hand_seen_ts
                if idle_elapsed >= STANDBY_TIMEOUT_SECONDS:
                    _system_mode = "standby"
                    reset_detection_state()
                    last_hand_status = False
                    asyncio.create_task(asyncio.to_thread(_update_device_system_status, "standby"))
                    print(
                        f"[standby] [SLEEP] Tidak ada tangan selama {int(idle_elapsed)}s — "
                        f"memasuki mode Smart Standby (low-rate polling)."
                    )
                    await result_manager.broadcast(
                        {
                            "type": "standby_status",
                            "mode": "standby",
                            "idle_seconds": round(idle_elapsed, 1),
                            "wake_latency_ms": _last_wake_latency_ms,
                            "ts": now,
                        }
                    )
                    await asyncio.sleep(STANDBY_POLL_INTERVAL)
                    continue

            # Broadcast perubahan status keberadaan tangan ke antarmuka pengguna
            if hand_now != last_hand_status:
                last_hand_status = hand_now
                await result_manager.broadcast(
                    {
                        "type": "hand_status",
                        "hand_detected": hand_now,
                        "fps": meta.get("fps", 0),
                        "ts": now,
                    }
                )

            # Broadcast hasil deteksi gestur valid (consume-once, anti-spam)
            if new_event:
                gloss = new_event["gloss"]
                conf = float(new_event["confidence"])

                # Picu umpan balik audio Active Buzzer GPIO 18 secara non-blocking (FR-07)
                beep_result = buzzer_module.buzzer.beep(reason=f"gesture:{gloss}")

                # Simpan ke SQLite WAL secara non-blocking
                asyncio.create_task(asyncio.to_thread(_save_activity_log, gloss, conf))

                await result_manager.broadcast(
                    {
                        "type": "gesture",
                        "gloss": gloss,
                        "confidence": conf,
                        "seq": new_event["seq"],
                        "ts": new_event["ts"],
                        "buzzer": beep_result,
                    }
                )
            elif meta.get("low_confidence") and (now - last_low_conf_broadcast >= 2.5):
                last_low_conf_broadcast = now
                await result_manager.broadcast(
                    {
                        "type": "warning",
                        "code": "low_confidence",
                        "message": "Gestur tidak dikenali, silakan ulangi peragaan tangan.",
                        "ts": now,
                    }
                )

            elapsed = time.perf_counter() - loop_start
            sleep_time = max(0.005, frame_budget - elapsed)
            await asyncio.sleep(sleep_time)

    except asyncio.CancelledError:
        print("AI Processor stopped.")


# ==========================================================
# AUTH
# ==========================================================


@app.post("/api/auth/login", response_model=Token)
async def login(
    user_data: UserLogin,
    db: Session = Depends(database.get_db),
):
    user = (
        db.query(models.User)
        .filter(models.User.username == user_data.username)
        .first()
    )

    if not user or not verify_password(user_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Username atau password salah",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akun ini tidak memiliki hak akses admin",
        )

    access_token = create_access_token(data={"sub": user.username})
    return {
        "access_token": access_token,
        "token_type": "bearer",
    }


# ==========================================================
# GESTURE CATALOG & CRUD
# ==========================================================


@app.get("/api/gesture/available")
async def get_available_gestures():
    return {"gestures": list(LABEL_MAP.values()) if LABEL_MAP else []}


@app.get("/api/gestures")
async def get_public_gestures(db: Session = Depends(database.get_db)):
    """
    Endpoint publik (tanpa login) untuk menampilkan Katalog Panduan Gestur BISINDO
    beserta video contoh peragaan kepada pengguna di halaman TranslationPage.
    """
    rows = db.query(models.Gesture).order_by(models.Gesture.name.asc()).all()
    if rows:
        return [
            {
                "id": g.id,
                "name": g.name,
                "label_model": g.label_model or g.name,
                "video_filename": g.video_filename,
            }
            for g in rows
        ]

    # Fallback ke daftar kosakata model AI bila tabel gestures belum diisi admin
    return [
        {
            "id": int(idx) + 1,
            "name": gloss,
            "label_model": gloss,
            "video_filename": None,
        }
        for idx, gloss in sorted(LABEL_MAP.items(), key=lambda x: int(x[0]))
    ]


@app.get(
    "/api/admin/gestures",
    response_model=list[schemas.GestureResponse],
)
async def get_gestures(
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(get_current_admin_user),
):
    return (
        db.query(models.Gesture)
        .order_by(models.Gesture.created_at.desc())
        .all()
    )


async def _save_uploaded_video(video: UploadFile) -> tuple[str, int]:
    """Validasi dan simpan file video secara streaming chunk (hemat RAM)."""
    extension = Path(video.filename or "").suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Format video tidak didukung (MP4/WebM/MOV/AVI)")

    if video.content_type not in ALLOWED_MIME:
        raise HTTPException(status_code=400, detail="Tipe MIME video tidak valid")

    filename = f"{uuid.uuid4()}{extension}"
    file_path = VIDEO_DIR / filename

    file_size = 0
    try:
        with open(file_path, "wb") as buffer:
            while True:
                chunk = await video.read(1024 * 1024)  # 1 MB per chunk
                if not chunk:
                    break
                file_size += len(chunk)
                if file_size > MAX_VIDEO_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail="Video melebihi batas maksimal (20MB)",
                    )
                buffer.write(chunk)
    except HTTPException:
        if file_path.exists():
            file_path.unlink()
        raise
    except Exception as e:
        if file_path.exists():
            file_path.unlink()
        raise HTTPException(status_code=500, detail=f"Gagal menyimpan video: {str(e)}")

    return filename, file_size


@app.post(
    "/api/admin/gestures",
    response_model=schemas.GestureResponse,
)
async def create_gesture(
    name: str = Form(...),
    label_model: Optional[str] = Form(None),
    video: UploadFile = File(...),
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(get_current_admin_user),
):
    clean_name = name.strip()
    existing = (
        db.query(models.Gesture)
        .filter(models.Gesture.name == clean_name)
        .first()
    )
    if existing:
        raise HTTPException(status_code=400, detail="Gesture sudah terdaftar")

    filename, file_size = await _save_uploaded_video(video)

    gesture = models.Gesture(
        name=clean_name,
        label_model=(label_model.strip() if label_model else clean_name),
        video_filename=filename,
    )
    db.add(gesture)
    db.commit()
    db.refresh(gesture)

    print(f"[UPLOAD] Saved: {filename} (Size: {file_size / 1024 / 1024:.2f} MB)")
    return gesture


@app.put(
    "/api/admin/gestures/{gesture_id}",
    response_model=schemas.GestureResponse,
)
async def update_gesture(
    gesture_id: int,
    name: str = Form(...),
    label_model: Optional[str] = Form(None),
    video: UploadFile | None = File(None),
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(get_current_admin_user),
):
    gesture = (
        db.query(models.Gesture)
        .filter(models.Gesture.id == gesture_id)
        .first()
    )
    if not gesture:
        raise HTTPException(status_code=404, detail="Gesture tidak ditemukan")

    clean_name = name.strip()
    duplicate = (
        db.query(models.Gesture)
        .filter(
            models.Gesture.name == clean_name,
            models.Gesture.id != gesture_id,
        )
        .first()
    )
    if duplicate:
        raise HTTPException(status_code=400, detail="Nama gesture sudah digunakan")

    gesture.name = clean_name
    if label_model is not None:
        gesture.label_model = label_model.strip() or clean_name

    if video is not None and video.filename:
        old_filename = gesture.video_filename
        filename, file_size = await _save_uploaded_video(video)
        gesture.video_filename = filename

        if old_filename:
            old_file = VIDEO_DIR / old_filename
            if old_file.exists():
                old_file.unlink()
        print(f"[UPDATE] Saved: {filename} (Size: {file_size / 1024 / 1024:.2f} MB)")

    db.commit()
    db.refresh(gesture)
    return gesture


@app.delete("/api/admin/gestures/{gesture_id}")
async def delete_gesture(
    gesture_id: int,
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(get_current_admin_user),
):
    gesture = (
        db.query(models.Gesture)
        .filter(models.Gesture.id == gesture_id)
        .first()
    )
    if not gesture:
        raise HTTPException(status_code=404, detail="Gesture tidak ditemukan")

    if gesture.video_filename:
        video_file = VIDEO_DIR / gesture.video_filename
        if video_file.exists():
            video_file.unlink()

    db.delete(gesture)
    db.commit()
    return {"message": "Gesture deleted successfully"}


# ==========================================================
# ACTIVITY LOGS
# ==========================================================


@app.get(
    "/api/admin/activity-logs",
    response_model=list[ActivityLogResponse],
)
async def get_activity_logs(
    limit: int = 100,
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(get_current_admin_user),
):
    return (
        db.query(models.ActivityLog)
        .order_by(models.ActivityLog.timestamp.desc())
        .limit(limit)
        .all()
    )


@app.delete("/api/admin/activity-logs/{log_id}")
async def delete_activity_log(
    log_id: int,
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(get_current_admin_user),
):
    log = (
        db.query(models.ActivityLog)
        .filter(models.ActivityLog.id == log_id)
        .first()
    )
    if not log:
        raise HTTPException(status_code=404, detail="Log tidak ditemukan")

    db.delete(log)
    db.commit()
    return {"message": "Log deleted successfully"}


@app.delete("/api/admin/activity-logs")
async def clear_all_logs(
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(get_current_admin_user),
):
    db.query(models.ActivityLog).delete()
    db.commit()
    return {"message": "All logs cleared"}


# ==========================================================
# STATISTICS (TERMASUK FREKUENSI KATA UNTUK GRAFIK UC-08)
# ==========================================================


@app.get(
    "/api/admin/statistics",
    response_model=StatisticsResponse,
)
async def get_statistics(
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(get_current_admin_user),
):
    total_gestures = db.query(models.ActivityLog).count()
    unique_gestures = (
        db.query(models.ActivityLog.gesture_text).distinct().count()
    )
    uptime_minutes = int((datetime.now() - _start_time).total_seconds() // 60)

    last_log = (
        db.query(models.ActivityLog)
        .order_by(models.ActivityLog.timestamp.desc())
        .first()
    )
    last_activity = last_log.timestamp if last_log else None

    freq_rows = (
        db.query(
            models.ActivityLog.gesture_text,
            func.count(models.ActivityLog.id).label("cnt"),
        )
        .group_by(models.ActivityLog.gesture_text)
        .order_by(func.count(models.ActivityLog.id).desc())
        .limit(10)
        .all()
    )
    top_gestures = [
        GestureFrequencyItem(gesture=row[0], count=int(row[1]))
        for row in freq_rows
    ]

    return StatisticsResponse(
        total_gestures=total_gestures,
        active_time_minutes=uptime_minutes,
        unique_gestures=unique_gestures,
        last_activity=last_activity,
        top_gestures=top_gestures,
    )


# ==========================================================
# SYSTEM STATUS & REAL HARDWARE TELEMETRY (FR-10 / TC-TEL-01)
# ==========================================================


@app.get(
    "/api/admin/system-status",
    response_model=SystemStatusResponse,
)
async def get_system_status(
    current_user: models.User = Depends(get_current_admin_user),
):
    hw = await asyncio.to_thread(telemetry.get_hardware_telemetry)
    db_ok, journal_mode = await asyncio.to_thread(database.check_database_health)
    ai = get_ai_metrics()
    buz = buzzer_module.buzzer.get_config()

    cam_open = camera.is_camera_open()
    uptime_seconds = int((datetime.now() - _start_time).total_seconds())
    idle_seconds = (
        round(max(0.0, time.time() - _last_hand_seen_ts), 1)
        if _system_mode in ("active", "standby") and _last_hand_seen_ts > 0
        else 0.0
    )

    return SystemStatusResponse(
        camera_online=cam_open,
        device_connected=db_ok,
        last_seen=datetime.now() if cam_open else None,
        device_name=hw["device_name"],
        platform=hw["platform"],
        cpu_temp_c=hw["cpu_temp_c"],
        cpu_percent=hw["cpu_percent"],
        ram_percent=hw["ram_percent"],
        ram_used_mb=hw["ram_used_mb"],
        ram_total_mb=hw["ram_total_mb"],
        uptime_seconds=uptime_seconds,
        model_loaded=ai["model_loaded"],
        database_online=db_ok,
        database_journal_mode=journal_mode,
        system_mode=_system_mode,
        idle_seconds=idle_seconds,
        standby_timeout_seconds=STANDBY_TIMEOUT_SECONDS,
        last_wake_latency_ms=_last_wake_latency_ms,
        active_clients=_active_video_clients,
        fps=ai["fps"],
        buzzer_muted=buz["muted"],
        buzzer_duration_ms=buz["duration_ms"],
        buzzer_locked=buz["locked_by_admin"],
        buzzer_hardware_mode=buz["hardware_mode"],
    )


# ==========================================================
# ACTIVE BUZZER CONTROL (FR-07 / TC-BUZ-01..02)
# ==========================================================


@app.get("/api/buzzer/config", response_model=BuzzerConfigResponse)
async def get_buzzer_config():
    return buzzer_module.buzzer.get_config()


@app.post("/api/buzzer/mute", response_model=BuzzerConfigResponse)
async def toggle_buzzer_mute_user(payload: BuzzerMuteUpdate):
    """Kontrol mute/unmute cepat di antarmuka pengguna (kecuali dikunci Admin)."""
    current = buzzer_module.buzzer.get_config()
    if current["locked_by_admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Kontrol buzzer sedang dikunci oleh Admin.",
        )
    updated = buzzer_module.buzzer.update_config(muted=payload.muted)
    await result_manager.broadcast(
        {
            "type": "buzzer_config",
            "config": updated,
            "ts": time.time(),
        }
    )
    return updated


@app.post("/api/admin/buzzer/config", response_model=BuzzerConfigResponse)
async def update_buzzer_config_admin(
    payload: BuzzerConfigUpdate,
    current_user: models.User = Depends(get_current_admin_user),
):
    """Kontrol penuh buzzer (mute, durasi bunyi, dan kunci user) khusus Admin."""
    updated = buzzer_module.buzzer.update_config(
        muted=payload.muted,
        duration_ms=payload.duration_ms,
        locked_by_admin=payload.locked_by_admin,
    )
    await result_manager.broadcast(
        {
            "type": "buzzer_config",
            "config": updated,
            "ts": time.time(),
        }
    )
    return updated


@app.post("/api/admin/buzzer/test")
async def test_buzzer_admin(
    current_user: models.User = Depends(get_current_admin_user),
):
    """Tes bunyi buzzer fisik khusus Admin agar tidak bisa di-spam dari perangkat kelas."""
    return buzzer_module.buzzer.beep(reason="admin_manual_test")


# ==========================================================
# EXPORT CSV (SAFE ESCAPING DENGAN MODUL CSV STANDAR)
# ==========================================================


@app.get("/api/admin/export")
async def export_logs_csv(
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(get_current_admin_user),
):
    logs = (
        db.query(models.ActivityLog)
        .order_by(models.ActivityLog.timestamp.desc())
        .all()
    )

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["ID", "Timestamp", "Gesture", "Confidence"])

    for log in logs:
        ts = log.timestamp.strftime("%Y-%m-%d %H:%M:%S") if log.timestamp else ""
        conf_str = f"{round(log.confidence * 100, 1)}%" if log.confidence is not None else ""
        writer.writerow([log.id, ts, log.gesture_text, conf_str])

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=activity_logs.csv"},
    )


# ==========================================================
# WEBSOCKET - VIDEO STREAM (EVENT-DRIVEN, SHARED JPEG)
# ==========================================================


@app.websocket("/ws/video")
async def websocket_video(websocket: WebSocket):
    global _active_video_clients, _latest_jpeg

    await websocket.accept()
    async with _state_lock:
        _active_video_clients += 1

    last_sent_seq = -1

    try:
        while True:
            async with _frame_condition:
                if _latest_frame_seq == last_sent_seq or _latest_jpeg is None:
                    try:
                        await asyncio.wait_for(_frame_condition.wait(), timeout=1.0)
                    except asyncio.TimeoutError:
                        continue
                jpeg_data = _latest_jpeg
                seq = _latest_frame_seq

            if jpeg_data is not None and seq != last_sent_seq:
                await websocket.send_bytes(jpeg_data)
                last_sent_seq = seq

    except (WebSocketDisconnect, asyncio.CancelledError):
        pass
    finally:
        async with _state_lock:
            _active_video_clients = max(0, _active_video_clients - 1)
            if _active_video_clients == 0:
                _latest_jpeg = None


# ==========================================================
# WEBSOCKET - RESULT (MULTI-CLIENT BROADCAST)
# ==========================================================


@app.websocket("/ws/result")
async def websocket_result(websocket: WebSocket):
    await result_manager.connect(websocket)
    try:
        await websocket.send_json(
            {
                "type": "connected",
                "status": "ready",
                "mode": _system_mode,
                "buzzer": buzzer_module.buzzer.get_config(),
                "ts": time.time(),
            }
        )
        # Keepalive loop untuk menerima pesan ping/perintah klien atau deteksi disconnect
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_json({"type": "pong", "ts": time.time()})
    except (WebSocketDisconnect, asyncio.CancelledError):
        pass
    finally:
        await result_manager.disconnect(websocket)


# ==========================================================
# ROOT
# ==========================================================


@app.get("/")
async def root():
    return {
        "message": "BRIDGECOM API",
        "status": "running",
        "version": "2.0.0",
    }
