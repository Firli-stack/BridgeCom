"""
schemas.py — Pydantic Schemas untuk API BridgeCom
"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class UserLogin(BaseModel):
    username: str
    password: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=6)


class Token(BaseModel):
    access_token: str
    token_type: str


class ActivityLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    id_device: Optional[int] = None
    id_gesture: Optional[int] = None
    timestamp: datetime
    gesture_text: str
    confidence: Optional[float] = None


class GestureFrequencyItem(BaseModel):
    gesture: str
    count: int


class StatisticsResponse(BaseModel):
    total_gestures: int
    active_time_minutes: int
    unique_gestures: int
    last_activity: Optional[datetime] = None
    top_gestures: list[GestureFrequencyItem] = Field(default_factory=list)


class SystemStatusResponse(BaseModel):
    # Status utama (backward-compatible)
    camera_online: bool
    device_connected: bool
    last_seen: Optional[datetime] = None

    # Telemetri perangkat keras riil (FR-10 / TC-TEL-01)
    device_name: str = "Raspberry Pi 4 Edge Gateway"
    platform: str = "unknown"
    cpu_temp_c: Optional[float] = None
    cpu_percent: float = 0.0
    ram_percent: float = 0.0
    ram_used_mb: float = 0.0
    ram_total_mb: float = 0.0
    uptime_seconds: int = 0

    # Status subsistem & efisiensi edge (FR-04, NFR-09, TC-WAL-01)
    model_loaded: bool = False
    database_online: bool = False
    database_journal_mode: str = "UNKNOWN"
    system_mode: str = "idle"  # idle | active | standby
    idle_seconds: float = 0.0
    standby_timeout_seconds: int = 60
    last_wake_latency_ms: Optional[float] = None
    active_clients: int = 0
    fps: float = 0.0
    buzzer_muted: bool = False
    buzzer_duration_ms: int = 150
    buzzer_locked: bool = False
    buzzer_hardware_mode: str = "simulation"


# =========================
# BUZZER SCHEMAS (FR-07)
# =========================

class BuzzerConfigResponse(BaseModel):
    muted: bool
    duration_ms: int
    locked_by_admin: bool = False
    gpio_pin: int
    hardware_mode: str
    is_beeping: bool = False
    last_beep_ts: Optional[float] = None


class BuzzerMuteUpdate(BaseModel):
    muted: bool


class BuzzerConfigUpdate(BaseModel):
    muted: Optional[bool] = None
    duration_ms: Optional[int] = Field(default=None, ge=50, le=1000)
    locked_by_admin: Optional[bool] = None


# =========================
# GESTURE CRUD SCHEMAS
# =========================

class GestureCreate(BaseModel):
    name: str
    label_model: Optional[str] = None


class GestureUpdate(BaseModel):
    name: str
    label_model: Optional[str] = None


class GestureResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    label_model: Optional[str] = None
    video_filename: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
