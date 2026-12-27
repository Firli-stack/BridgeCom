"""
change_pass.py — Ganti password user via terminal
Usage: python change_pass.py <username> <password_baru>
Contoh: python change_pass.py admin password_baru_123
"""
import os
import sys

# Pastikan folder script ini ada di path Python
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from auth import get_password_hash
from database import Base, SessionLocal, engine, ensure_schema_migrations
import models


def change_password(username: str, new_password: str):
    Base.metadata.create_all(bind=engine)
    ensure_schema_migrations()

    db = SessionLocal()
    try:
        user = db.query(models.User).filter(models.User.username == username).first()
        if not user:
            print(f"[ERROR] User '{username}' tidak ditemukan di database.")
            return

        user.hashed_password = get_password_hash(new_password)
        db.commit()
        print(f"[OK] Password untuk '{username}' berhasil diubah.")
    except Exception as e:
        print(f"[ERROR] Gagal mengubah password: {e}")
    finally:
        db.close()


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("[WARN] Format argumen tidak valid.")
        print("Usage: python change_pass.py <username> <password_baru>")
        print("Contoh: python change_pass.py admin password_baru_123")
    else:
        change_password(sys.argv[1], sys.argv[2])
