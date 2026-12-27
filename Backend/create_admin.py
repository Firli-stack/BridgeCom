"""
create_admin.py — Buat akun admin pertama & perangkat edge default
"""
import os
import sys

# Pastikan folder script ini ada di path Python
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database import Base, SessionLocal, engine, ensure_schema_migrations
import models
from auth import get_password_hash


def create_first_admin():
    # 1. Buat tabel database jika belum ada & jalankan migrasi ringan
    Base.metadata.create_all(bind=engine)
    ensure_schema_migrations()

    # 2. Inisialisasi session database
    db = SessionLocal()

    try:
        # Cek apakah admin sudah ada
        admin = db.query(models.User).filter(models.User.username == "admin").first()
        if admin:
            print("[INFO] Admin sudah ada! Tidak perlu dibuat lagi.")
        else:
            admin = models.User(
                username="admin",
                hashed_password=get_password_hash("admin123"),
                is_admin=True,
            )
            db.add(admin)
            db.commit()
            db.refresh(admin)

            print("[OK] Admin berhasil dibuat!")
            print("Username: admin")
            print("Password: admin123")
            print("[INFO] Ganti password ini nanti lewat database atau script change_pass.py.")

        # Pastikan record device default juga tersedia (sesuai ERD 4 tabel)
        device_code = os.getenv("DEVICE_ID", "bridgecom-rpi4-01")
        device_name = os.getenv("DEVICE_NAME", "Raspberry Pi 4 Edge Gateway")
        device = (
            db.query(models.Device)
            .filter(models.Device.device_code == device_code)
            .first()
        )
        if not device:
            device = models.Device(
                id_admin=admin.id,
                device_code=device_code,
                nama_device=device_name,
                status_device="online",
                status_sistem="idle",
            )
            db.add(device)
            db.commit()
            print(f"[OK] Perangkat default '{device_name}' ({device_code}) berhasil didaftarkan.")

    except Exception as e:
        print(f"[ERROR] Error saat membuat admin: {e}")

    finally:
        db.close()


if __name__ == "__main__":
    create_first_admin()
