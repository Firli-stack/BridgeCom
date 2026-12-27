"""
models.py — Database Models (ERD 4 Entitas: users, devices, gestures, activity_logs)
"""
from datetime import datetime
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
)
from sqlalchemy.orm import relationship
from database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    is_admin = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.now)

    devices = relationship("Device", back_populates="admin")


class Device(Base):
    __tablename__ = "devices"

    id = Column(Integer, primary_key=True, index=True)
    id_admin = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    device_code = Column(String(64), unique=True, index=True, nullable=False)
    nama_device = Column(String(120), nullable=False)
    status_device = Column(String(30), default="online", nullable=False)
    status_sistem = Column(String(30), default="active", nullable=False)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    admin = relationship("User", back_populates="devices")
    activity_logs = relationship("ActivityLog", back_populates="device")


class Gesture(Base):
    __tablename__ = "gestures"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False)
    label_model = Column(String(100), nullable=True)
    video_filename = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(
        DateTime,
        default=datetime.now,
        onupdate=datetime.now,
    )

    activity_logs = relationship("ActivityLog", back_populates="gesture")


class ActivityLog(Base):
    __tablename__ = "activity_logs"

    id = Column(Integer, primary_key=True, index=True)
    id_device = Column(Integer, ForeignKey("devices.id", ondelete="SET NULL"), nullable=True)
    id_gesture = Column(Integer, ForeignKey("gestures.id", ondelete="SET NULL"), nullable=True)
    timestamp = Column(DateTime, default=datetime.now, index=True)
    gesture_text = Column(String(100), nullable=False, index=True)
    confidence = Column(Float, nullable=True)

    device = relationship("Device", back_populates="activity_logs")
    gesture = relationship("Gesture", back_populates="activity_logs")
