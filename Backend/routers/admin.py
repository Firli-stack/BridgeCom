"""
routers/admin.py — Manajemen log aktivitas, statistik, telemetri riil, dan ekspor CSV.
"""
import asyncio
import csv
import io
import time
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

import buzzer as buzzer_module
import camera
import database
import models
import telemetry
from auth import get_current_admin_user
from gesture import get_ai_metrics
from schemas import (
    ActivityLogResponse,
    GestureFrequencyItem,
    StatisticsResponse,
    SystemStatusResponse,
)
from state import STANDBY_TIMEOUT_SECONDS, runtime

router = APIRouter(prefix="/api/admin", tags=["Admin"])


@router.get("/activity-logs", response_model=list[ActivityLogResponse])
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


@router.delete("/activity-logs/{log_id}")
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


@router.delete("/activity-logs")
async def clear_all_logs(
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(get_current_admin_user),
):
    db.query(models.ActivityLog).delete()
    db.commit()
    return {"message": "All logs cleared"}


@router.get("/statistics", response_model=StatisticsResponse)
async def get_statistics(
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(get_current_admin_user),
):
    total_gestures = db.query(models.ActivityLog).count()
    unique_gestures = (
        db.query(models.ActivityLog.gesture_text).distinct().count()
    )
    uptime_minutes = int((datetime.now() - runtime.start_time).total_seconds() // 60)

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


@router.get("/system-status", response_model=SystemStatusResponse)
async def get_system_status(
    current_user: models.User = Depends(get_current_admin_user),
):
    hw = await asyncio.to_thread(telemetry.get_hardware_telemetry)
    db_ok, journal_mode = await asyncio.to_thread(database.check_database_health)
    ai = get_ai_metrics()
    buz = buzzer_module.buzzer.get_config()

    cam_open = camera.is_camera_open()
    uptime_seconds = int((datetime.now() - runtime.start_time).total_seconds())
    idle_seconds = (
        round(max(0.0, time.time() - runtime.last_hand_seen_ts), 1)
        if runtime.system_mode in ("active", "standby") and runtime.last_hand_seen_ts > 0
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
        system_mode=runtime.system_mode,
        idle_seconds=idle_seconds,
        standby_timeout_seconds=STANDBY_TIMEOUT_SECONDS,
        last_wake_latency_ms=runtime.last_wake_latency_ms,
        active_clients=runtime.active_video_clients,
        fps=ai["fps"],
        buzzer_muted=buz["muted"],
        buzzer_duration_ms=buz["duration_ms"],
        buzzer_locked=buz["locked_by_admin"],
        buzzer_hardware_mode=buz["hardware_mode"],
    )


@router.get("/export")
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
