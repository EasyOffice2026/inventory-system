import os
from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

BASE_DIR = os.path.dirname(os.path.dirname(__file__))
DATA_DIR = os.environ.get("DATA_DIR") or ("/data" if os.path.isdir("/data") else os.path.join(BASE_DIR, "data"))
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

DATABASE_URL = os.environ.get("DATABASE_URL") or f"sqlite:///{os.path.join(DATA_DIR, 'inventory.db')}"
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)

if DATABASE_URL.startswith("sqlite"):
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False, "timeout": 30})

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(conn, _):
        cur = conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA busy_timeout=30000")
        cur.close()
else:
    engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_size=5, max_overflow=5)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Columns added after the first release; create_all() does not alter existing tables.
ADDED_COLUMNS = [
    ("users", "whatsapp_alerts", "BOOLEAN NOT NULL DEFAULT {false}"),
    ("items", "reserved_qty", "INTEGER NOT NULL DEFAULT 0"),
    ("items", "track_rolls", "BOOLEAN NOT NULL DEFAULT {false}"),
    ("stock_movements", "roll_id", "INTEGER REFERENCES fabric_rolls(id)"),
    ("usage_requests", "roll_id", "INTEGER REFERENCES fabric_rolls(id)"),
    ("companies", "hrm_brand_id", "INTEGER"),
    ("users", "hrm_user_id", "INTEGER"),
    ("companies", "match_threshold", "INTEGER NOT NULL DEFAULT 80"),
    ("item_photos", "embedding", "{blob}"),
]
ADDED_INDEXES = [
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_companies_hrm_brand ON companies (hrm_brand_id)",
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_users_hrm_company ON users (company_id, hrm_user_id)",
]


def migrate():
    from sqlalchemy import inspect, text
    pg = engine.dialect.name == "postgresql"
    false, blob = ("false", "BYTEA") if pg else ("0", "BLOB")
    with engine.begin() as conn:
        insp = inspect(conn)
        for table, column, ddl in ADDED_COLUMNS:
            if column not in {c["name"] for c in insp.get_columns(table)}:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl.format(false=false, blob=blob)}"))
        for ddl in ADDED_INDEXES:
            conn.execute(text(ddl))
