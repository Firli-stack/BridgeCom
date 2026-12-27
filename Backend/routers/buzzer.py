"""
routers/buzzer.py — Endpoint kontrol Active Buzzer GPIO 18 (User mute & Admin full control).
"""
import time

from fastapi import APIRouter, Depends, HTTPException, status

import buzzer as buzzer_module
import models
from auth import get_current_admin_user
from schemas import BuzzerConfigResponse, BuzzerConfigUpdate, BuzzerMuteUpdate
from state import result_manager

router = APIRouter(tags=["Buzzer"])


@router.get("/api/buzzer/config", response_model=BuzzerConfigResponse)
async def get_buzzer_config():
    return buzzer_module.buzzer.get_config()


@router.post("/api/buzzer/mute", response_model=BuzzerConfigResponse)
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


@router.post("/api/admin/buzzer/config", response_model=BuzzerConfigResponse)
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


@router.post("/api/admin/buzzer/test")
async def test_buzzer_admin(
    current_user: models.User = Depends(get_current_admin_user),
):
    """Tes bunyi buzzer fisik khusus Admin."""
    return buzzer_module.buzzer.beep(reason="admin_manual_test")
