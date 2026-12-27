"""
routers/gestures.py — Katalog publik panduan BISINDO & CRUD Gestur Admin.
"""
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

import database
import models
import schemas
from auth import get_current_admin_user
from gesture import LABEL_MAP
from state import VIDEO_DIR

router = APIRouter(tags=["Gestures"])

ALLOWED_EXTENSIONS = {".mp4", ".webm", ".mov", ".avi"}
ALLOWED_MIME = {
    "video/mp4",
    "video/webm",
    "video/quicktime",
    "video/x-msvideo",
}
MAX_VIDEO_SIZE = 20 * 1024 * 1024  # 20 MB


async def _save_uploaded_video(video: UploadFile) -> tuple[str, int]:
    """Validasi dan simpan file video secara streaming chunk (hemat RAM)."""
    extension = Path(video.filename or "").suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Format video tidak didukung (MP4/WebM/MOV/AVI)",
        )

    if video.content_type not in ALLOWED_MIME:
        raise HTTPException(status_code=400, detail="Tipe MIME video tidak valid")

    filename = f"{uuid.uuid4()}{extension}"
    file_path = VIDEO_DIR / filename

    file_size = 0
    try:
        with open(file_path, "wb") as buffer:
            while True:
                chunk = await video.read(1024 * 1024)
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


@router.get("/api/gesture/available")
async def get_available_gestures():
    return {"gestures": list(LABEL_MAP.values()) if LABEL_MAP else []}


@router.get("/api/gestures")
async def get_public_gestures(db: Session = Depends(database.get_db)):
    """Endpoint publik (tanpa login) untuk katalog panduan gestur BISINDO pengguna."""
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

    return [
        {
            "id": int(idx) + 1,
            "name": gloss,
            "label_model": gloss,
            "video_filename": None,
        }
        for idx, gloss in sorted(LABEL_MAP.items(), key=lambda x: int(x[0]))
    ]


@router.get("/api/admin/gestures", response_model=list[schemas.GestureResponse])
async def get_gestures(
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(get_current_admin_user),
):
    return (
        db.query(models.Gesture)
        .order_by(models.Gesture.created_at.desc())
        .all()
    )


@router.post("/api/admin/gestures", response_model=schemas.GestureResponse)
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


@router.put("/api/admin/gestures/{gesture_id}", response_model=schemas.GestureResponse)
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


@router.delete("/api/admin/gestures/{gesture_id}")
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
