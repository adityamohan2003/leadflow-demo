"""SQLite storage. Swap for PostgreSQL/Supabase in production: the SQL is standard."""
import json
import os
import sqlite3
from datetime import datetime, timezone

from flask import g

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    name                TEXT NOT NULL,
    suburb              TEXT,
    developer           TEXT,
    stage               TEXT,
    expected_completion TEXT
);

CREATE TABLE IF NOT EXISTS leads (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at       TEXT NOT NULL,
    full_name        TEXT NOT NULL,
    email            TEXT NOT NULL,
    phone            TEXT,
    price_entered    INTEGER,
    cashback_estimate INTEGER,
    message          TEXT,
    source           TEXT DEFAULT 'website',
    buyer_type       TEXT,
    budget_aud       INTEGER,
    suburbs          TEXT,            -- JSON list
    timeline_months  INTEGER,
    finance_status   TEXT,
    bedrooms         INTEGER,
    summary          TEXT,
    follow_up_draft  TEXT,
    score            TEXT,            -- hot / warm / cold
    score_points     INTEGER,
    score_reasons    TEXT,            -- JSON list
    extracted_by     TEXT,            -- ai / fallback rules
    status           TEXT DEFAULT 'new',   -- new, needs_review, follow_up_sent, reserved
    assigned_to      TEXT,
    alerted_at       TEXT,
    seconds_to_alert REAL,
    project_id       INTEGER REFERENCES projects(id)
);

CREATE TABLE IF NOT EXISTS project_updates (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  INTEGER NOT NULL REFERENCES projects(id),
    created_at  TEXT NOT NULL,
    stage       TEXT NOT NULL,
    notes       TEXT
);

CREATE TABLE IF NOT EXISTS update_messages (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    update_id  INTEGER NOT NULL REFERENCES project_updates(id),
    lead_id    INTEGER NOT NULL REFERENCES leads(id),
    subject    TEXT,
    body       TEXT,
    status     TEXT DEFAULT 'draft'   -- draft, sent
);

CREATE TABLE IF NOT EXISTS outbox (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT NOT NULL,
    to_email    TEXT NOT NULL,
    subject     TEXT NOT NULL,
    body        TEXT NOT NULL,
    kind        TEXT,
    status      TEXT NOT NULL,     -- sent, preview, failed
    detail      TEXT
);

CREATE TABLE IF NOT EXISTS activity_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT NOT NULL,
    kind        TEXT NOT NULL,
    lead_id     INTEGER,
    ok          INTEGER NOT NULL,
    latency_ms  INTEGER,
    detail      TEXT
);

CREATE INDEX IF NOT EXISTS idx_leads_created ON leads(created_at);
CREATE INDEX IF NOT EXISTS idx_leads_email ON leads(email);
"""


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path=None):
    path = path or config.DATABASE_PATH
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_db():
    if "db" not in g:
        g.db = connect()
    return g.db


def close_db(_exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db(conn):
    conn.executescript(SCHEMA)
    conn.commit()


def log_activity(conn, kind, ok, lead_id=None, latency_ms=None, detail=""):
    conn.execute(
        "INSERT INTO activity_log (created_at, kind, lead_id, ok, latency_ms, detail) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (now_iso(), kind, lead_id, 1 if ok else 0, latency_ms, detail[:2000]),
    )
    conn.commit()


def lead_to_dict(row):
    d = dict(row)
    d["suburbs"] = json.loads(d["suburbs"]) if d.get("suburbs") else []
    d["score_reasons"] = json.loads(d["score_reasons"]) if d.get("score_reasons") else []
    return d
