"""
camera.py — Manajemen kamera OpenCV dengan auto-detect multi-platform,
optimasi V4L2 MJPG untuk Raspberry Pi 4, thread-safe locking, dan auto-reconnect.
"""
import os
import platform
import threading
import time
from typing import Optional
import cv2

_cap = None
_lock = threading.Lock()
_last_failed_time = 0.0
_last_error: Optional[str] = None
_last_frame_ts: float = 0.0

RETRY_COOLDOWN = 3.0  # Jeda detik sebelum mencoba deteksi ulang jika gagal
CAMERA_WIDTH = int(os.getenv("CAMERA_WIDTH", "640"))
CAMERA_HEIGHT = int(os.getenv("CAMERA_HEIGHT", "480"))
CAMERA_FPS = int(os.getenv("CAMERA_FPS", "20"))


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


def init_camera():
    global _cap, _last_failed_time, _last_error
    with _lock:
        if _cap is not None and _cap.isOpened():
            return _cap

        # Cegah CPU spike / blocking loop jika kamera sedang tidak tersedia
        if time.time() - _last_failed_time < RETRY_COOLDOWN:
            return None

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
                        _cap = cap
                        _last_error = None
                        return _cap
                    cap.release()
        else:
            print(f"[camera] Membuka streaming video dari: {source_env}")
            cap = cv2.VideoCapture(source_env)
            if cap.isOpened():
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                print(f"[camera] [OK] Stream kamera {source_env} berhasil terhubung!")
                _cap = cap
                _last_error = None
                return _cap
            cap.release()

        _last_failed_time = time.time()
        _last_error = "Kamera tidak tersedia / gagal diakses. Periksa koneksi fisik USB webcam."
        print("[camera] [WARN] Tidak ada kamera yang terdeteksi! Pastikan koneksi & izin kamera aktif.")
        return None


def release_camera():
    global _cap, _last_error
    with _lock:
        if _cap is not None:
            try:
                _cap.release()
            except Exception as e:
                print(f"[camera] Error releasing camera: {e}")
            _cap = None
        _last_error = None


def is_camera_open() -> bool:
    """Status fisik riil apakah handle kamera OpenCV sedang terbuka."""
    with _lock:
        return _cap is not None and _cap.isOpened()


def get_camera_error() -> Optional[str]:
    """Ambil pesan error terakhir bila kamera gagal dibuka."""
    with _lock:
        return _last_error


def get_last_frame_ts() -> float:
    """Timestamp frame terakhir yang berhasil dibaca."""
    with _lock:
        return _last_frame_ts


def get_frame():
    global _cap, _last_error, _last_frame_ts
    if _cap is None or not _cap.isOpened():
        init_camera()
        if _cap is None:
            return None

    with _lock:
        if _cap is None or not _cap.isOpened():
            return None
        ret, frame = _cap.read()
        if not ret or frame is None:
            print("[camera] [WARN] Frame read gagal. Me-reset pointer kamera...")
            _last_error = "Koneksi frame kamera terputus. Mencoba menyambung ulang..."
            try:
                _cap.release()
            except Exception:
                pass
            _cap = None
            return None
        _last_error = None
        _last_frame_ts = time.time()
        return frame
