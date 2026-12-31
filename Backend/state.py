"""
state.py — State runtime terpusat & WebSocket Connection Manager untuk BridgeCom.
Memisahkan state bersama agar router FastAPI dan loop AI tetap modular tanpa circular import.
"""
import asyncio
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import WebSocket

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
VIDEO_DIR = UPLOAD_DIR / "gesture-videos"
VIDEO_DIR.mkdir(parents=True, exist_ok=True)

TARGET_STREAM_FPS = max(5, int(os.getenv("TARGET_STREAM_FPS", "18")))
JPEG_QUALITY = int(os.getenv("JPEG_QUALITY", "65"))
STANDBY_TIMEOUT_SECONDS = max(5, int(os.getenv("STANDBY_TIMEOUT_SECONDS", "60")))
STANDBY_POLL_INTERVAL = max(0.15, float(os.getenv("STANDBY_POLL_INTERVAL", "0.4")))
DEVICE_CODE = os.getenv("DEVICE_ID", "bridgecom-rpi4-01")
DEVICE_NAME = os.getenv("DEVICE_NAME", "Raspberry Pi 4 Edge Gateway")


class ResultConnectionManager:
    """Mengelola koneksi /ws/result, broadcast paralel, dan peran Auto-Host vs Viewer."""

    def __init__(self):
        self._connections: set[WebSocket] = set()
        self._host_ws: Optional[WebSocket] = None
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket) -> str:
        await websocket.accept()
        async with self._lock:
            self._connections.add(websocket)
            if self._host_ws is None:
                self._host_ws = websocket
                return "host"
            return "viewer"

    async def disconnect(self, websocket: WebSocket) -> Optional[WebSocket]:
        promoted: Optional[WebSocket] = None
        async with self._lock:
            self._connections.discard(websocket)
            if self._host_ws is websocket:
                self._host_ws = next(iter(self._connections), None)
                promoted = self._host_ws
        return promoted

    async def is_host(self, websocket: WebSocket) -> bool:
        async with self._lock:
            return self._host_ws is websocket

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


class RuntimeState:
    """Menyimpan metrik operasional dan status mode Smart Standby secara terpusat."""

    def __init__(self):
        self.start_time: datetime = datetime.now()
        self.device_db_id: Optional[int] = None
        self.is_shutting_down: bool = False

        # Video broadcast state
        self.latest_jpeg: Optional[bytes] = None
        self.latest_frame_seq: int = 0
        self.frame_condition = asyncio.Condition()
        self.active_video_clients: int = 0
        self.client_lock = asyncio.Lock()

        # Smart Standby state (FR-04 / NFR-09)
        self.system_mode: str = "idle"  # idle | active | standby
        self.last_hand_seen_ts: float = 0.0
        self.last_wake_latency_ms: Optional[float] = None


result_manager = ResultConnectionManager()
runtime = RuntimeState()
