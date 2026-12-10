"""SQLite database: table definitions and small helper functions.

The audit_log table is append-only: two triggers block any UPDATE or DELETE.
"""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime

from app.config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS sites (
    site_id          TEXT PRIMARY KEY,
    name             TEXT NOT NULL,
    city             TEXT NOT NULL,
    aliases          TEXT NOT NULL DEFAULT '[]',       -- JSON list of spoken names
    amc_tier         TEXT NOT NULL CHECK (amc_tier IN ('gold', 'silver', 'none')),
    amc_valid_until  TEXT                              -- ISO date, NULL if no AMC
);

CREATE TABLE IF NOT EXISTS assets (
    asset_id         TEXT PRIMARY KEY,
    site_id          TEXT NOT NULL REFERENCES sites(site_id),
    label            TEXT NOT NULL,
    asset_type       TEXT NOT NULL,
    model            TEXT NOT NULL,
    serial_no        TEXT NOT NULL UNIQUE,
    aliases          TEXT NOT NULL DEFAULT '[]',
    install_date     TEXT NOT NULL,
    warranty_until   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS visits (
    visit_id         TEXT PRIMARY KEY,                  -- VS-0001
    site_id          TEXT NOT NULL REFERENCES sites(site_id),
    asset_id         TEXT NOT NULL REFERENCES assets(asset_id),
    technician       TEXT NOT NULL,
    work_done        TEXT NOT NULL,
    parts_replaced   TEXT NOT NULL DEFAULT '',
    created_at       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tickets (
    ticket_id        TEXT PRIMARY KEY,                  -- TK-0001 / CP-0001 / WC-0001
    site_id          TEXT NOT NULL REFERENCES sites(site_id),
    asset_id         TEXT NOT NULL REFERENCES assets(asset_id),
    ticket_type      TEXT NOT NULL
                     CHECK (ticket_type IN ('service', 'compliance', 'warranty_claim')),
    severity         TEXT NOT NULL CHECK (severity IN ('critical', 'high', 'normal')),
    coverage         TEXT NOT NULL,
    sla_hours        INTEGER NOT NULL,
    due_by           TEXT NOT NULL,
    escalated        INTEGER NOT NULL DEFAULT 0,
    description      TEXT NOT NULL,
    status           TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed')),
    created_by       TEXT NOT NULL,
    created_at       TEXT NOT NULL
);

-- A write the agent wants to do, waiting for the human to confirm.
CREATE TABLE IF NOT EXISTS pending_actions (
    action_id        TEXT PRIMARY KEY,
    session_id       TEXT NOT NULL,
    tool             TEXT NOT NULL,
    payload          TEXT NOT NULL,                     -- JSON
    summary          TEXT NOT NULL,
    status           TEXT NOT NULL DEFAULT 'pending'
                     CHECK (status IN ('pending', 'confirmed', 'cancelled', 'blocked')),
    created_at       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    ts               TEXT NOT NULL,
    session_id       TEXT NOT NULL,
    actor            TEXT NOT NULL,
    event            TEXT NOT NULL,   -- policy_check | action_proposed | action_confirmed | ...
    tool             TEXT NOT NULL DEFAULT '',
    transcript       TEXT NOT NULL DEFAULT '',
    payload          TEXT NOT NULL DEFAULT '{}',
    result           TEXT NOT NULL DEFAULT '{}',
    sop_chunk_ids    TEXT NOT NULL DEFAULT '[]'
);

CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;

CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
"""


def now() -> datetime:
    return datetime.now(UTC)


def now_iso() -> str:
    return now().isoformat(timespec="seconds")


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    """Open a connection, commit on success, always close."""
    conn = sqlite3.connect(settings.db_path)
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


def next_id(conn: sqlite3.Connection, table: str, id_column: str, prefix: str) -> str:
    """Return the next readable ID, e.g. TK-0007. Table/column names are fixed in code."""
    count = conn.execute(
        f"SELECT COUNT(*) FROM {table} WHERE {id_column} LIKE ?", (f"{prefix}-%",)
    ).fetchone()[0]
    return f"{prefix}-{count + 1:04d}"


def write_audit(
    conn: sqlite3.Connection,
    *,
    session_id: str,
    actor: str,
    event: str,
    tool: str = "",
    transcript: str = "",
    payload: dict | None = None,
    result: dict | None = None,
    sop_chunk_ids: list[str] | None = None,
) -> None:
    conn.execute(
        """INSERT INTO audit_log
           (ts, session_id, actor, event, tool, transcript, payload, result, sop_chunk_ids)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            now_iso(),
            session_id,
            actor,
            event,
            tool,
            transcript,
            json.dumps(payload or {}, ensure_ascii=False),
            json.dumps(result or {}, ensure_ascii=False, default=str),
            json.dumps(sop_chunk_ids or []),
        ),
    )


def rows(cursor: sqlite3.Cursor) -> list[dict]:
    return [dict(r) for r in cursor.fetchall()]
