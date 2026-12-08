import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).parent / "monkeypeek.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS sorters (
    device_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    motor_running INTEGER NOT NULL DEFAULT 0,
    fault INTEGER NOT NULL DEFAULT 0,
    last_seen TEXT,
    pending_command TEXT,
    last_command_status TEXT,
    item_count INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS telemetry_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL,
    motor_running INTEGER NOT NULL,
    fault INTEGER NOT NULL,
    uptime_ms INTEGER,
    item_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS command_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL,
    command TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    acked_at TEXT
);
"""


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, ddl: str) -> None:
    existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {ddl}")


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(SCHEMA)
        _ensure_column(conn, "sorters", "item_count", "item_count INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "telemetry_log", "item_count", "item_count INTEGER NOT NULL DEFAULT 0")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def upsert_sorter_status(
    device_id: str, motor_running: bool, fault: bool, item_count: int = 0
) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO sorters (device_id, name, motor_running, fault, last_seen, item_count)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(device_id) DO UPDATE SET
                motor_running = excluded.motor_running,
                fault = excluded.fault,
                last_seen = excluded.last_seen,
                item_count = sorters.item_count + excluded.item_count
            """,
            (device_id, device_id, int(motor_running), int(fault), now_iso(), item_count),
        )
        conn.execute(
            """
            INSERT INTO telemetry_log (device_id, motor_running, fault, uptime_ms, item_count, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (device_id, int(motor_running), int(fault), None, item_count, now_iso()),
        )


def get_pending_command(device_id: str) -> str | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT pending_command FROM sorters WHERE device_id = ?", (device_id,)
        ).fetchone()
        return row["pending_command"] if row else None


def request_command(device_id: str, command: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "UPDATE sorters SET pending_command = ? WHERE device_id = ?",
            (command, device_id),
        )
        conn.execute(
            """
            INSERT INTO command_log (device_id, command, status, created_at)
            VALUES (?, ?, 'requested', ?)
            """,
            (device_id, command, now_iso()),
        )


def ack_command(device_id: str, command: str, status: str) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE sorters SET pending_command = NULL, last_command_status = ?
            WHERE device_id = ?
            """,
            (status, device_id),
        )
        conn.execute(
            """
            UPDATE command_log SET status = ?, acked_at = ?
            WHERE device_id = ? AND command = ? AND status = 'requested'
            """,
            (status, now_iso(), device_id, command),
        )


def list_sorters() -> list[sqlite3.Row]:
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM sorters ORDER BY device_id"
        ).fetchall()
