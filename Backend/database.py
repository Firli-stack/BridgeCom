"""
database.py — Konfigurasi Database SQLite (Mode WAL untuk Konkurensi Tinggi di Raspberry Pi 4)
"""
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import declarative_base, sessionmaker

# SQLite database file
SQLALCHEMY_DATABASE_URL = "sqlite:///./bridgecom.db"

# Create engine dengan timeout agar tahan terhadap penulisan konkuren
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={
        "check_same_thread": False,
        "timeout": 15,
    },
    pool_pre_ping=True,
)


@event.listens_for(engine, "connect")
def _set_sqlite_pragma(dbapi_connection, _connection_record):
    """Aktifkan mode WAL, foreign keys, dan optimasi I/O SD Card Raspberry Pi."""
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.execute("PRAGMA busy_timeout=5000;")
        cursor.execute("PRAGMA temp_store=MEMORY;")
    finally:
        cursor.close()


# Session
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base
Base = declarative_base()


def ensure_schema_migrations():
    """
    Migrasi ringan otomatis agar database bridgecom.db lama tetap kompatibel
    dengan skema ERD 4 tabel (devices, label_model, FK id_device & id_gesture).
    """
    migrations = [
        ("gestures", "label_model", "ALTER TABLE gestures ADD COLUMN label_model VARCHAR(100)"),
        ("activity_logs", "id_device", "ALTER TABLE activity_logs ADD COLUMN id_device INTEGER REFERENCES devices(id)"),
        ("activity_logs", "id_gesture", "ALTER TABLE activity_logs ADD COLUMN id_gesture INTEGER REFERENCES gestures(id)"),
    ]
    with engine.begin() as conn:
        for table_name, col_name, alter_sql in migrations:
            cols = [
                row[1]
                for row in conn.execute(text(f"PRAGMA table_info({table_name})")).fetchall()
            ]
            if cols and col_name not in cols:
                conn.execute(text(alter_sql))
                print(f"[DB] Migrasi kolom baru: {table_name}.{col_name}")


def check_database_health() -> tuple[bool, str]:
    """Periksa status koneksi database dan mode jurnal SQLite secara riil."""
    try:
        with engine.connect() as conn:
            mode = conn.execute(text("PRAGMA journal_mode;")).scalar()
            return True, str(mode or "unknown").upper()
    except Exception as e:
        print(f"[DB] Health check gagal: {e}")
        return False, "ERROR"


# Dependency untuk get database session
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
