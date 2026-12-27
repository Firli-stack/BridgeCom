"""
telemetry.py — Pembacaan Telemetri Fisik Perangkat Keras Riil (Raspberry Pi 4 / Linux / Dev)
Mengambil suhu CPU, utilisasi CPU, penggunaan RAM, dan identitas perangkat secara non-blocking.
"""
import os
import platform
from pathlib import Path
from typing import Optional

try:
    import psutil

    # Prime cpu_percent sekali saat import agar pemanggilan berikutnya non-blocking (< 1ms)
    psutil.cpu_percent(interval=None)
    PSUTIL_AVAILABLE = True
except ImportError:
    psutil = None
    PSUTIL_AVAILABLE = False

THERMAL_ZONE_PATH = Path("/sys/class/thermal/thermal_zone0/temp")
RPI_MODEL_PATH = Path("/proc/device-tree/model")


def detect_platform_label() -> str:
    """Deteksi nama platform (otomatis mendeteksi model Raspberry Pi bila berjalan di RPi)."""
    if RPI_MODEL_PATH.exists():
        try:
            model_str = RPI_MODEL_PATH.read_text(encoding="utf-8", errors="ignore").strip("\x00\n ")
            if model_str:
                return model_str
        except OSError:
            pass
    return f"{platform.system()} ({platform.machine()})"


def read_cpu_temperature() -> Optional[float]:
    """
    Baca suhu CPU dalam Celsius (°C).
    Prioritas 1: /sys/class/thermal/thermal_zone0/temp (standar Raspberry Pi OS / Linux).
    Prioritas 2: psutil.sensors_temperatures() bila didukung OS.
    """
    if THERMAL_ZONE_PATH.exists():
        try:
            raw = THERMAL_ZONE_PATH.read_text(encoding="utf-8").strip()
            if raw:
                return round(int(raw) / 1000.0, 1)
        except (OSError, ValueError):
            pass

    if PSUTIL_AVAILABLE and hasattr(psutil, "sensors_temperatures"):
        try:
            temps = psutil.sensors_temperatures()
            if temps:
                for key in ("cpu_thermal", "soc_thermal", "coretemp", "k10temp", "acpitz"):
                    if key in temps and temps[key]:
                        return round(float(temps[key][0].current), 1)
                # Ambil sensor pertama yang tersedia sebagai fallback
                first_group = next(iter(temps.values()))
                if first_group:
                    return round(float(first_group[0].current), 1)
        except Exception:
            pass

    return None


def get_hardware_telemetry() -> dict:
    """Ambil snapshot telemetri CPU, RAM, suhu prosesor, dan identitas perangkat."""
    device_name = os.getenv("DEVICE_NAME", "Raspberry Pi 4 Edge Gateway")
    cpu_temp_c = read_cpu_temperature()

    if PSUTIL_AVAILABLE:
        cpu_percent = round(float(psutil.cpu_percent(interval=None)), 1)
        vm = psutil.virtual_memory()
        ram_percent = round(float(vm.percent), 1)
        ram_used_mb = round(vm.used / (1024 * 1024), 1)
        ram_total_mb = round(vm.total / (1024 * 1024), 1)
    else:
        cpu_percent = 0.0
        ram_percent = 0.0
        ram_used_mb = 0.0
        ram_total_mb = 0.0

    return {
        "device_name": device_name,
        "platform": detect_platform_label(),
        "cpu_temp_c": cpu_temp_c,
        "cpu_percent": cpu_percent,
        "ram_percent": ram_percent,
        "ram_used_mb": ram_used_mb,
        "ram_total_mb": ram_total_mb,
    }
