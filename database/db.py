import sqlite3
from pathlib import Path
from werkzeug.security import generate_password_hash
from config.settings import Config


def get_connection() -> sqlite3.Connection:
    db_path = Path(Config.DATABASE_PATH)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    schema_path = Path(__file__).resolve().parent / "schema.sql"
    schema_sql = schema_path.read_text(encoding="utf-8")

    with get_connection() as conn:
        conn.executescript(schema_sql)
        seed_admin_user(conn)
        conn.commit()


def seed_admin_user(conn: sqlite3.Connection) -> None:
    existing = conn.execute(
        "SELECT id FROM users WHERE username = ?",
        (Config.ADMIN_USERNAME,),
    ).fetchone()

    if existing is None:
        password_hash = generate_password_hash(Config.ADMIN_PASSWORD)
        conn.execute(
            "INSERT INTO users (username, email, password_hash, role) VALUES (?, ?, ?, ?)",
            (
                Config.ADMIN_USERNAME,
                f"{Config.ADMIN_USERNAME}@shopsage.local",
                password_hash,
                "admin",
            ),
        )