"""
camera.py — Manajemen kamera OpenCV berlatensi rendah (Latest-Frame Grabber Thread)
Dioptimalkan untuk Raspberry Pi 4 (USB V4L2 MJPG) & IP Webcam / RTSP:
- Background grabber thread terus menguras buffer OpenCV sehingga get_frame() selalu
  mendapatkan 1 frame paling segar tanpa delay antrean.
- Pembukaan VideoCapture dilakukan DI LUAR lock + timeout 4 detik agar tidak pernah
  memblokir event loop FastAPI (anti-hang / anti-deadlock).
- Mendukung CAMERA_ROTATE (0, 90, 180, 270) dan pembatasan dimensi tampilan.
"""
import os
import platform
import threading
import time
from typing import Optional

import cv2
import numpy as np

_cap = None
_cap_lock = threading.Lock()
_init_lock = threading.Lock()
_frame_lock = threading.Lock()

_camera_open_flag: bool = False
_latest_frame: Optional[np.ndarray] = None
_last_frame_ts: float = 0.0
_last_failed_time: float = 0.0
_last_error: Optional[str] = None

_grabber_thread: Optional[threading.Thread] = None
_grabber_stop = threading.Event()

RETRY_COOLDOWN = 3.0
CAMERA_WIDTH = int(os.getenv("CAMERA_WIDTH", "640"))
CAMERA_HEIGHT = int(os.getenv("CAMERA_HEIGHT", "480"))
CAMERA_FPS = int(os.getenv("CAMERA_FPS", "20"))
CAMERA_MAX_WIDTH = int(os.getenv("CAMERA_MAX_WIDTH", "720"))
CAMERA_ROTATE = int(os.getenv("CAMERA_ROTATE", "0")) % 360

_ROTATE_MAP = {
    90: cv2.ROTATE_90_CLOCKWISE,
    180: cv2.ROTATE_180,
    270: cv2.ROTATE_90_COUNTERCLOCKWISE,
}


def _configure_capture(cap: cv2.VideoCapture, is_windows: bool):
    """Konfigurasi resolusi, FPS, buffer minimal, dan MJPG di Linux/Raspberry Pi."""
    if not is_windows:
        try:
            cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        except Exception:
            pass
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)
    cap.set(cv2.CAP_PROP_FPS, CAMERA_FPS)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)


def _postprocess_frame(frame: np.ndarray) -> np.ndarray:
    """Terapkan rotasi (jika diset) dan batas lebar maksimal agar tetap hemat CPU."""
    rot_code = _ROTATE_MAP.get(CAMERA_ROTATE)
    if rot_code is not None:
        frame = cv2.rotate(frame, rot_code)

    h, w = frame.shape[:2]
    if w > CAMERA_MAX_WIDTH:
        scale = CAMERA_MAX_WIDTH / float(w)
        frame = cv2.resize(
            frame,
            (CAMERA_MAX_WIDTH, int(h * scale)),
            interpolation=cv2.INTER_AREA,
        )
    return frame


def _grabber_loop():
    """Thread latar belakang yang memiliki cap secara eksklusif (hindari C++ deadlock OpenCV)."""
    global _cap, _camera_open_flag, _latest_frame, _last_frame_ts, _last_error

    try:
        while not _grabber_stop.is_set():
            with _cap_lock:
                cap = _cap

            if cap is None or not cap.isOpened():
                _camera_open_flag = False
                break

            ret, raw = cap.read()
            if _grabber_stop.is_set():
                break

            if not ret or raw is None:
                print("[camera] [WARN] Frame read gagal. Me-reset pointer kamera...")
                _last_error = "Koneksi frame kamera terputus. Mencoba menyambung ulang..."
                break

            processed = _postprocess_frame(raw)
            with _frame_lock:
                _latest_frame = processed
                _last_frame_ts = time.time()
            _last_error = None
    finally:
        # Hanya grabber thread yang memanggil cap.release() — aman dari race condition C++ FFmpeg
        with _cap_lock:
            if _cap is not None:
                try:
                    _cap.release()
                except Exception as e:
                    print(f"[camera] Error releasing camera: {e}")
                _cap = None
            _camera_open_flag = False
        with _frame_lock:
            _latest_frame = None


def _ensure_grabber_running():
    global _grabber_thread
    if _grabber_thread is None or not _grabber_thread.is_alive():
        _grabber_stop.clear()
        _grabber_thread = threading.Thread(target=_grabber_loop, daemon=True)
        _grabber_thread.start()


def _open_capture_blocking():
    """Buka VideoCapture di luar _cap_lock agar tidak pernah memblokir request API."""
    source_env = os.getenv("CAMERA_SOURCE", "0").strip()
    is_windows = platform.system().lower() == "windows"

    if source_env.isdigit():
        target_indices = [int(source_env)]
        for idx in range(3):
            if idx not in target_indices:
                target_indices.append(idx)

        for idx in target_indices:
            print(f"[camera] Mencoba membuka kamera index {idx}...")
            if is_windows:
                cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
            else:
                cap = cv2.VideoCapture(idx, cv2.CAP_V4L2)
                if not cap.isOpened():
                    cap = cv2.VideoCapture(idx)

            if cap.isOpened():
                _configure_capture(cap, is_windows)
                ret, frame = cap.read()
                if ret and frame is not None:
                    print(f"[camera] [OK] Kamera index {idx} berhasil dibuka!")
                    return cap, frame
                cap.release()
        return None, None

    print(f"[camera] Membuka streaming video dari: {source_env}")
    # Set timeout koneksi & baca agar tidak hang permanen bila IP Webcam mati
    os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "timeout;4000000"
    cap = cv2.VideoCapture(source_env)
    if cap.isOpened():
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        if hasattr(cv2, "CAP_PROP_OPEN_TIMEOUT_MSEC"):
            cap.set(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 4000)
        if hasattr(cv2, "CAP_PROP_READ_TIMEOUT_MSEC"):
            cap.set(cv2.CAP_PROP_READ_TIMEOUT_MSEC, 4000)
        ret, frame = cap.read()
        if ret and frame is not None:
            print(f"[camera] [OK] Stream kamera {source_env} berhasil terhubung!")
            return cap, frame
    cap.release()
    return None, None


def init_camera():
    global _cap, _camera_open_flag, _last_failed_time, _last_error, _latest_frame, _last_frame_ts

    if _camera_open_flag:
        return _cap

    if not _init_lock.acquire(blocking=False):
        return None

    try:
        if _camera_open_flag:
            return _cap

        if time.time() - _last_failed_time < RETRY_COOLDOWN:
            return None

        cap, first_frame = _open_capture_blocking()
        if cap is not None and first_frame is not None:
            processed = _postprocess_frame(first_frame)
            with _cap_lock:
                _cap = cap
                _camera_open_flag = True
                _last_error = None
            with _frame_lock:
                _latest_frame = processed
                _last_frame_ts = time.time()
            _ensure_grabber_running()
            return _cap

        _last_failed_time = time.time()
        _last_error = "Kamera tidak tersedia / gagal diakses. Periksa koneksi kamera atau IP Webcam."
        print("[camera] [WARN] Tidak ada kamera yang terdeteksi! Pastikan koneksi & izin kamera aktif.")
        return None
    finally:
        _init_lock.release()


def release_camera():
    global _camera_open_flag, _last_error, _latest_frame, _grabber_thread
    _grabber_stop.set()
    _camera_open_flag = False
    _last_error = None
    t = _grabber_thread
    if t is not None and t.is_alive():
        t.join(timeout=1.5)
    with _frame_lock:
        _latest_frame = None


def is_camera_open() -> bool:
    """Lock-free check agar tidak pernah memblokir event loop FastAPI."""
    return _camera_open_flag


def get_camera_error() -> Optional[str]:
    """Ambil pesan error terakhir bila kamera gagal dibuka."""
    return _last_error


def get_last_frame_ts() -> float:
    """Timestamp frame terakhir yang berhasil dibaca."""
    with _frame_lock:
        return _last_frame_ts


def get_frame() -> Optional[np.ndarray]:
    """Ambil salinan 1 frame paling segar secara instan tanpa menunggu antrean buffer."""
    if not _camera_open_flag:
        init_camera()
        if not _camera_open_flag:
            return None

    with _frame_lock:
        if _latest_frame is None:
            return None
        return _latest_frame.copy()
