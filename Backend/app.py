"""
app.py — Entrypoint Backend BridgeCom (FastAPI + WebSocket Real-Time + AI Pipeline).
Route REST dipisahkan ke paket `routers/` agar struktur kode bersih dan mudah dirawat.
"""
import asyncio
import json
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

import cv2
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func

import buzzer as buzzer_module
import camera
import database
import models
from camera import get_frame
from gesture import (
    MODELS_DIR,
    detect_hand_standby_probe,
    draw_latest_landmarks,
    ingest_external_keypoints,
    process_ai_frame,
    reset_detection_state,
)

AI_MODE = os.getenv("AI_MODE", "server").lower()
from routers import admin as admin_router
from routers import auth as auth_router
from routers import buzzer as buzzer_router
from routers import gestures as gestures_router
from state import (
    DEVICE_CODE,
    DEVICE_NAME,
    JPEG_QUALITY,
    STANDBY_POLL_INTERVAL,
    STANDBY_TIMEOUT_SECONDS,
    TARGET_STREAM_FPS,
    VIDEO_DIR,
    result_manager,
    runtime,
)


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


def _update_device_system_status(status_sistem: str):
    """Perbarui kolom status_sistem pada tabel devices secara sinkron di worker thread."""
    if runtime.device_db_id is None:
        return
    db = database.SessionLocal()
    try:
        device = db.query(models.Device).filter(models.Device.id == runtime.device_db_id).first()
        if device and device.status_sistem != status_sistem:
            device.status_sistem = status_sistem
            db.commit()
    except Exception as e:
        print(f"[DB] Gagal update status_sistem device: {e}")
    finally:
        db.close()


def _save_activity_log(gloss: str, confidence: float):
    """Simpan riwayat deteksi ke SQLite WAL di worker thread non-blocking."""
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
            id_device=runtime.device_db_id,
            id_gesture=gesture_row.id if gesture_row else None,
            gesture_text=gloss,
            confidence=float(confidence),
        )
        db.add(log)
        db.commit()
    except Exception as e:
        print(f"[DB] Gagal menyimpan log aktivitas: {e}")
    finally:
        db.close()


async def _publish_jpeg_frame(frame, quality: int):
    """Encode frame JPEG sekali saja dan distribusikan ke semua klien /ws/video."""
    success, encoded = await asyncio.to_thread(
        cv2.imencode,
        ".jpg",
        frame,
        [cv2.IMWRITE_JPEG_QUALITY, quality],
    )
    if success:
        jpeg_bytes = encoded.tobytes()
        async with runtime.frame_condition:
            runtime.latest_jpeg = jpeg_bytes
            runtime.latest_frame_seq += 1
            runtime.frame_condition.notify_all()


async def ai_processor():
    """Loop pemrosesan kamera, Smart Standby, inferensi AI, dan broadcast WebSocket."""
    frame_budget = 1.0 / TARGET_STREAM_FPS
    last_camera_error_broadcast = 0.0
    last_hand_status: Optional[bool] = None
    last_low_conf_broadcast = 0.0
    low_conf_streak = 0
    last_standby_probe_ts = 0.0
    ai_worker_task: Optional[asyncio.Task] = None

    async def _run_ai_step(ai_frame):
        nonlocal last_hand_status, last_low_conf_broadcast, low_conf_streak
        try:
            new_event, meta = await asyncio.to_thread(process_ai_frame, ai_frame)
            now_ai = time.time()
            hand_now = bool(meta.get("hand_detected", False))

            if hand_now:
                runtime.last_hand_seen_ts = now_ai
            else:
                idle_elapsed = now_ai - runtime.last_hand_seen_ts
                if idle_elapsed >= STANDBY_TIMEOUT_SECONDS and runtime.system_mode == "active":
                    runtime.system_mode = "standby"
                    reset_detection_state()
                    last_hand_status = False
                    asyncio.create_task(asyncio.to_thread(_update_device_system_status, "standby"))
                    print(
                        f"[standby] [SLEEP] Tidak ada tangan selama {int(idle_elapsed)}s — "
                        "memasuki mode Smart Standby."
                    )
                    await result_manager.broadcast(
                        {
                            "type": "standby_status",
                            "mode": "standby",
                            "idle_seconds": round(idle_elapsed, 1),
                            "wake_latency_ms": runtime.last_wake_latency_ms,
                            "ts": now_ai,
                        }
                    )
                    return

            if hand_now != last_hand_status:
                last_hand_status = hand_now
                await result_manager.broadcast(
                    {
                        "type": "hand_status",
                        "hand_detected": hand_now,
                        "fps": meta.get("fps", 0),
                        "ts": now_ai,
                    }
                )

            if new_event:
                low_conf_streak = 0
                gloss = new_event["gloss"]
                conf = float(new_event["confidence"])

                beep_result = buzzer_module.buzzer.beep(reason=f"gesture:{gloss}")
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
            elif meta.get("low_confidence"):
                low_conf_streak += 1
                if low_conf_streak >= 3 and (now_ai - last_low_conf_broadcast >= 7.0):
                    low_conf_streak = 0
                    last_low_conf_broadcast = now_ai
                    await result_manager.broadcast(
                        {
                            "type": "warning",
                            "code": "low_confidence",
                            "message": "Gestur belum terbaca jelas — coba peragakan ulang atau cek Panduan Gestur.",
                            "ts": now_ai,
                        }
                    )
        except Exception as e:
            print(f"[ai_worker] [ERROR] Gagal memproses frame AI: {e}")
        finally:
            # Beri ruang napas CPU di Raspberry Pi 4 agar stream video tetap mulus
            await asyncio.sleep(0.05)

    try:
        while not runtime.is_shutting_down:
            if runtime.active_video_clients <= 0:
                if camera.is_camera_open():
                    camera.release_camera()
                    reset_detection_state()
                if runtime.system_mode != "idle":
                    runtime.system_mode = "idle"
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
            if runtime.system_mode == "idle":
                runtime.system_mode = "active"
                runtime.last_hand_seen_ts = now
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

            # Mode Smart Standby: AI low-rate polling 0.4s, preview tetap halus ~10 FPS
            if runtime.system_mode == "standby":
                if AI_MODE != "hybrid" and (now - last_standby_probe_ts) >= STANDBY_POLL_INTERVAL:
                    wake_probe_start = time.perf_counter()
                    last_standby_probe_ts = now
                    hand_found = await asyncio.to_thread(detect_hand_standby_probe, frame)

                    if hand_found:
                        await asyncio.to_thread(process_ai_frame, frame.copy())
                        wake_ms = round((time.perf_counter() - wake_probe_start) * 1000.0, 1)
                        runtime.last_wake_latency_ms = wake_ms
                        runtime.system_mode = "active"
                        runtime.last_hand_seen_ts = time.time()
                        last_hand_status = True
                        asyncio.create_task(asyncio.to_thread(_update_device_system_status, "active"))

                        print(f"[standby] [WAKE] Tangan terdeteksi kembali (wake latency: {wake_ms} ms)")
                        await result_manager.broadcast(
                            {
                                "type": "standby_status",
                                "mode": "active",
                                "idle_seconds": 0.0,
                                "wake_latency_ms": wake_ms,
                                "ts": runtime.last_hand_seen_ts,
                            }
                        )
                        draw_latest_landmarks(frame)
                        await _publish_jpeg_frame(frame, JPEG_QUALITY)
                        await asyncio.sleep(0.01)
                        continue

                await _publish_jpeg_frame(frame, 55)
                elapsed = time.perf_counter() - loop_start
                await asyncio.sleep(max(0.01, 0.10 - elapsed))
                continue

            # Mode Aktif:
            # - hybrid: RPi 4 hanya stream video mulus (~20 FPS), MediaPipe jalan di GPU browser,
            #           lalu keypoint 108 fitur masuk ke /ws/result untuk TFLite 7.2ms + Buzzer GPIO 18.
            # - server: MediaPipe + TFLite jalan penuh di server (laptop/PC).
            if AI_MODE != "hybrid":
                if ai_worker_task is None or ai_worker_task.done():
                    ai_worker_task = asyncio.create_task(_run_ai_step(frame.copy()))
                draw_latest_landmarks(frame)

            await _publish_jpeg_frame(frame, JPEG_QUALITY)

            elapsed = time.perf_counter() - loop_start
            await asyncio.sleep(max(0.005, frame_budget - elapsed))

    except asyncio.CancelledError:
        print("AI Processor stopped.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    database.Base.metadata.create_all(bind=database.engine)
    database.ensure_schema_migrations()
    runtime.device_db_id = _ensure_default_device()

    buzzer_module.buzzer.beep_pattern(count=2, duration_ms=120, gap_ms=100, reason="system_ready")

    ai_task = asyncio.create_task(ai_processor())
    app.state.ai_task = ai_task

    yield

    runtime.is_shutting_down = True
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

app.mount(
    "/mp_models",
    StaticFiles(directory=str(MODELS_DIR)),
    name="mp_models",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router.router)
app.include_router(gestures_router.router)
app.include_router(admin_router.router)
app.include_router(buzzer_router.router)


@app.websocket("/ws/video")
async def websocket_video(websocket: WebSocket):
    await websocket.accept()
    async with runtime.client_lock:
        runtime.active_video_clients += 1

    last_sent_seq = -1

    try:
        while True:
            async with runtime.frame_condition:
                if runtime.latest_frame_seq == last_sent_seq or runtime.latest_jpeg is None:
                    try:
                        await asyncio.wait_for(runtime.frame_condition.wait(), timeout=1.0)
                    except asyncio.TimeoutError:
                        continue
                jpeg_data = runtime.latest_jpeg
                seq = runtime.latest_frame_seq

            if jpeg_data is not None and seq != last_sent_seq:
                await websocket.send_bytes(jpeg_data)
                last_sent_seq = seq

    except (WebSocketDisconnect, asyncio.CancelledError):
        pass
    finally:
        async with runtime.client_lock:
            runtime.active_video_clients = max(0, runtime.active_video_clients - 1)
            if runtime.active_video_clients == 0:
                runtime.latest_jpeg = None


@app.websocket("/ws/result")
async def websocket_result(websocket: WebSocket):
    role = await result_manager.connect(websocket)
    last_hybrid_low_conf = 0.0
    hybrid_low_conf_streak = 0
    try:
        await websocket.send_json(
            {
                "type": "connected",
                "status": "ready",
                "role": role,
                "mode": runtime.system_mode,
                "ai_mode": AI_MODE,
                "buzzer": buzzer_module.buzzer.get_config(),
                "ts": time.time(),
            }
        )
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_json({"type": "pong", "ts": time.time()})
                continue

            if AI_MODE == "hybrid" and await result_manager.is_host(websocket):
                try:
                    msg = json.loads(data)
                except Exception:
                    continue
                if msg.get("type") == "keypoints":
                    kp = msg.get("kp") or []
                    hand_now = bool(msg.get("hand_detected", False))
                    client_fps = int(msg.get("fps", 20))
                    now_h = time.time()

                    if hand_now:
                        was_standby = runtime.system_mode == "standby"
                        runtime.last_hand_seen_ts = now_h
                        if runtime.system_mode != "active":
                            runtime.system_mode = "active"
                            wake_ms = 25.0 if was_standby else None
                            if was_standby:
                                runtime.last_wake_latency_ms = wake_ms
                                print(f"[standby] [WAKE] Tangan terdeteksi kembali (hybrid wake: {wake_ms} ms)")
                            asyncio.create_task(asyncio.to_thread(_update_device_system_status, "active"))
                            await result_manager.broadcast(
                                {
                                    "type": "standby_status",
                                    "mode": "active",
                                    "idle_seconds": 0.0,
                                    "wake_latency_ms": wake_ms,
                                    "ts": now_h,
                                }
                            )
                    elif runtime.system_mode == "active":
                        idle_elapsed = now_h - runtime.last_hand_seen_ts
                        if idle_elapsed >= STANDBY_TIMEOUT_SECONDS:
                            runtime.system_mode = "standby"
                            reset_detection_state()
                            asyncio.create_task(asyncio.to_thread(_update_device_system_status, "standby"))
                            print(
                                f"[standby] [SLEEP] Tidak ada tangan selama {int(idle_elapsed)}s — "
                                "memasuki mode Smart Standby (hybrid)."
                            )
                            await result_manager.broadcast(
                                {
                                    "type": "standby_status",
                                    "mode": "standby",
                                    "idle_seconds": round(idle_elapsed, 1),
                                    "wake_latency_ms": runtime.last_wake_latency_ms,
                                    "ts": now_h,
                                }
                            )
                            continue

                    new_event, meta = await asyncio.to_thread(
                        ingest_external_keypoints, kp, hand_now, client_fps
                    )
                    if new_event:
                        hybrid_low_conf_streak = 0
                        gloss = new_event["gloss"]
                        conf = float(new_event["confidence"])
                        beep_result = buzzer_module.buzzer.beep(reason=f"gesture:{gloss}")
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
                    elif meta.get("low_confidence"):
                        hybrid_low_conf_streak += 1
                        if hybrid_low_conf_streak >= 3 and (now_h - last_hybrid_low_conf >= 7.0):
                            hybrid_low_conf_streak = 0
                            last_hybrid_low_conf = now_h
                            await result_manager.broadcast(
                                {
                                    "type": "warning",
                                    "code": "low_confidence",
                                    "message": "Gestur belum terbaca jelas — coba peragakan ulang atau cek Panduan Gestur.",
                                    "ts": now_h,
                                }
                            )
    except (WebSocketDisconnect, asyncio.CancelledError):
        pass
    finally:
        promoted = await result_manager.disconnect(websocket)
        if promoted is not None:
            try:
                await promoted.send_json({"type": "role_changed", "role": "host", "ts": time.time()})
            except Exception:
                pass


@app.get("/")
async def root():
    return {
        "message": "BRIDGECOM API",
        "status": "running",
        "version": "2.0.0",
    }
