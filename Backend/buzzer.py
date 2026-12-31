"""
buzzer.py — Driver Active Buzzer GPIO 18 (Pin 12) untuk Raspberry Pi 4
Mendukung:
- Auto-detect hardware Raspberry Pi (gpiozero / RPi.GPIO) dengan fallback simulasi aman di Windows/Docker.
- Kontrol toggle / mute dan pengaturan durasi bunyi (50–1000 ms) sesuai FR-07 & TC-BUZ-01..03.
- Non-blocking & anti-overlap lock agar bunyi tidak bertumpuk dan tidak menghambat pipeline AI.
"""
import os
import threading
import time
from typing import Optional


class ActiveBuzzerController:
    def __init__(self, gpio_pin: int = 18, default_duration_ms: int = 150):
        self.gpio_pin = gpio_pin
        self._muted = False
        self._locked_by_admin = False
        self._duration_ms = self._clamp_duration(default_duration_ms)
        self._lock = threading.Lock()
        self._is_beeping = False
        self._last_beep_ts: Optional[float] = None
        self._hardware_mode = "simulation"
        self._device = None
        self._rpi_gpio = None

        self._init_hardware()

    @staticmethod
    def _clamp_duration(duration_ms: int) -> int:
        return max(50, min(1000, int(duration_ms)))

    def _init_hardware(self):
        """Inisialisasi pin GPIO 18 jika berjalan di Raspberry Pi, selain itu mode simulasi."""
        try:
            from gpiozero import OutputDevice  # type: ignore

            self._device = OutputDevice(self.gpio_pin, active_high=True, initial_value=False)
            self._hardware_mode = "gpiozero"
            print(f"[buzzer] [OK] Active Buzzer aktif pada GPIO {self.gpio_pin} (gpiozero).")
            return
        except Exception:
            pass

        try:
            import RPi.GPIO as GPIO  # type: ignore

            GPIO.setwarnings(False)
            GPIO.setmode(GPIO.BCM)
            GPIO.setup(self.gpio_pin, GPIO.OUT, initial=GPIO.LOW)
            self._rpi_gpio = GPIO
            self._hardware_mode = "rpi_gpio"
            print(f"[buzzer] [OK] Active Buzzer aktif pada GPIO {self.gpio_pin} (RPi.GPIO).")
            return
        except Exception:
            pass

        self._hardware_mode = "simulation"
        print(
            f"[buzzer] [INFO] Hardware GPIO tidak terdeteksi — berjalan dalam mode simulasi "
            f"(target GPIO {self.gpio_pin} / Pin 12)."
        )

    def _set_pin(self, high: bool):
        if self._hardware_mode == "gpiozero" and self._device is not None:
            if high:
                self._device.on()
            else:
                self._device.off()
        elif self._hardware_mode == "rpi_gpio" and self._rpi_gpio is not None:
            self._rpi_gpio.output(
                self.gpio_pin,
                self._rpi_gpio.HIGH if high else self._rpi_gpio.LOW,
            )

    def _beep_worker(self, duration_ms: int, reason: str):
        try:
            self._set_pin(True)
            if self._hardware_mode == "simulation":
                print(
                    f"[buzzer] [SIM] BEEP GPIO {self.gpio_pin} selama {duration_ms}ms "
                    f"(alasan: {reason})"
                )
            time.sleep(duration_ms / 1000.0)
        except Exception as e:
            print(f"[buzzer] Error saat membunyikan buzzer: {e}")
        finally:
            try:
                self._set_pin(False)
            except Exception:
                pass
            with self._lock:
                self._is_beeping = False
                self._last_beep_ts = time.time()

    def beep(self, duration_ms: Optional[int] = None, reason: str = "gesture_detected") -> dict:
        """
        Picu bunyi pendek non-blocking.
        Mengembalikan status apakah buzzer dibunyikan atau diabaikan (mute/overlap).
        """
        with self._lock:
            if self._muted:
                return {
                    "beeped": False,
                    "reason": "muted",
                    "muted": True,
                    "duration_ms": self._duration_ms,
                    "hardware_mode": self._hardware_mode,
                }
            if self._is_beeping:
                return {
                    "beeped": False,
                    "reason": "busy_anti_overlap",
                    "muted": False,
                    "duration_ms": self._duration_ms,
                    "hardware_mode": self._hardware_mode,
                }
            dur = self._clamp_duration(duration_ms) if duration_ms is not None else self._duration_ms
            self._is_beeping = True

        threading.Thread(
            target=self._beep_worker,
            args=(dur, reason),
            daemon=True,
        ).start()

        return {
            "beeped": True,
            "reason": reason,
            "muted": False,
            "duration_ms": dur,
            "hardware_mode": self._hardware_mode,
        }

    def get_config(self) -> dict:
        with self._lock:
            return {
                "muted": self._muted,
                "duration_ms": self._duration_ms,
                "locked_by_admin": self._locked_by_admin,
                "gpio_pin": self.gpio_pin,
                "hardware_mode": self._hardware_mode,
                "is_beeping": self._is_beeping,
                "last_beep_ts": self._last_beep_ts,
            }

    def update_config(
        self,
        muted: Optional[bool] = None,
        duration_ms: Optional[int] = None,
        locked_by_admin: Optional[bool] = None,
    ) -> dict:
        with self._lock:
            if muted is not None:
                self._muted = bool(muted)
                if self._muted:
                    try:
                        self._set_pin(False)
                    except Exception:
                        pass
            if duration_ms is not None:
                self._duration_ms = self._clamp_duration(duration_ms)
            if locked_by_admin is not None:
                self._locked_by_admin = bool(locked_by_admin)
            return {
                "muted": self._muted,
                "duration_ms": self._duration_ms,
                "locked_by_admin": self._locked_by_admin,
                "gpio_pin": self.gpio_pin,
                "hardware_mode": self._hardware_mode,
                "is_beeping": self._is_beeping,
                "last_beep_ts": self._last_beep_ts,
            }

    def beep_pattern(
        self,
        count: int = 2,
        duration_ms: int = 120,
        gap_ms: int = 100,
        reason: str = "system_ready",
    ) -> dict:
        """Bunyikan pola beep berulang (misal 2x beep saat sistem siap)."""
        dur_s = self._clamp_duration(duration_ms) / 1000.0
        gap_s = max(0.05, min(gap_ms, 500) / 1000.0)
        pulses = max(1, min(int(count), 5))

        def _worker():
            for i in range(pulses):
                with self._lock:
                    if self._muted:
                        return
                    self._is_beeping = True
                try:
                    if self._hardware_mode == "simulation":
                        print(
                            f"[buzzer] [SIM] BEEP #{i + 1}/{pulses} GPIO {self.gpio_pin} "
                            f"selama {int(dur_s * 1000)}ms (alasan: {reason})"
                        )
                    else:
                        self._set_pin(True)
                    time.sleep(dur_s)
                finally:
                    try:
                        self._set_pin(False)
                    except Exception:
                        pass
                    with self._lock:
                        self._is_beeping = False
                        self._last_beep_ts = time.time()
                if i < pulses - 1:
                    time.sleep(gap_s)

        threading.Thread(target=_worker, daemon=True).start()
        return {"triggered": True, "count": pulses, "reason": reason}

    def cleanup(self):
        """Pastikan pin GPIO kembali LOW dan dibersihkan saat backend berhenti."""
        try:
            self._set_pin(False)
            if self._hardware_mode == "gpiozero" and self._device is not None:
                self._device.close()
            elif self._hardware_mode == "rpi_gpio" and self._rpi_gpio is not None:
                self._rpi_gpio.cleanup(self.gpio_pin)
        except Exception as e:
            print(f"[buzzer] Error cleanup GPIO: {e}")


_BUZZER_PIN = int(os.getenv("BUZZER_GPIO_PIN", "18"))
_BUZZER_DURATION_MS = int(os.getenv("BUZZER_DURATION_MS", "150"))

buzzer = ActiveBuzzerController(
    gpio_pin=_BUZZER_PIN,
    default_duration_ms=_BUZZER_DURATION_MS,
)
