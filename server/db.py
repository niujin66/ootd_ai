"""SQLite persistence for the OOTD AI minimal backend (task 4 + P1-1 multi-person metadata).

Stores published catalog versions and their assets.  Asset files themselves
live under the configured assets root; the database records the storage
directory and per-asset SHA-256/size so file serving never joins arbitrary
user paths.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS catalog_versions (
    person_id         TEXT NOT NULL,
    catalog_version   TEXT NOT NULL,
    pose_id           TEXT NOT NULL,
    content_digest    TEXT NOT NULL,
    storage_dir       TEXT NOT NULL,
    published_at      TEXT NOT NULL,
    display_name      TEXT NOT NULL DEFAULT '',
    body_measurements TEXT NOT NULL DEFAULT '{}',
    PRIMARY KEY (person_id, catalog_version)
);
CREATE TABLE IF NOT EXISTS assets (
    person_id       TEXT NOT NULL,
    catalog_version TEXT NOT NULL,
    asset_id        TEXT NOT NULL,
    asset_type      TEXT NOT NULL,
    relative_file   TEXT NOT NULL,
    source          TEXT NOT NULL,
    display_name    TEXT,
    tags            TEXT NOT NULL DEFAULT '[]',
    available       INTEGER NOT NULL DEFAULT 0,
    slot            TEXT NOT NULL DEFAULT 'inner_top',
    layer           INTEGER NOT NULL DEFAULT 1,
    covers_slots    TEXT NOT NULL DEFAULT '[]',
    size_bytes      INTEGER NOT NULL,
    sha256          TEXT NOT NULL,
    PRIMARY KEY (person_id, catalog_version, asset_id),
    FOREIGN KEY (person_id, catalog_version)
        REFERENCES catalog_versions(person_id, catalog_version) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS recommender_usage (
    day   TEXT PRIMARY KEY,
    calls INTEGER NOT NULL DEFAULT 0
);
"""

_VERSION_MIGRATION_COLUMNS = (
    ("display_name", "TEXT NOT NULL DEFAULT ''"),
    ("body_measurements", "TEXT NOT NULL DEFAULT '{}'"),
)

_ASSET_MIGRATION_COLUMNS = (
    ("slot", "TEXT NOT NULL DEFAULT 'inner_top'"),
    ("layer", "INTEGER NOT NULL DEFAULT 1"),
    ("covers_slots", "TEXT NOT NULL DEFAULT '[]'"),
)


def connect(db_path: str | Path) -> sqlite3.Connection:
    """Open a connection with WAL mode, busy timeout, FK enforcement and manual txn control."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA busy_timeout=5000;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    ver_cols = {
        row["name"] for row in conn.execute("PRAGMA table_info(catalog_versions)").fetchall()
    }
    for col_name, col_def in _VERSION_MIGRATION_COLUMNS:
        if col_name not in ver_cols:
            conn.execute(f"ALTER TABLE catalog_versions ADD COLUMN {col_name} {col_def}")

    existing_cols = {
        row["name"] for row in conn.execute("PRAGMA table_info(assets)").fetchall()
    }
    for col_name, col_def in _ASSET_MIGRATION_COLUMNS:
        if col_name not in existing_cols:
            conn.execute(f"ALTER TABLE assets ADD COLUMN {col_name} {col_def}")


def get_version(conn: sqlite3.Connection, person_id: str, catalog_version: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM catalog_versions WHERE person_id=? AND catalog_version=?",
        (person_id, catalog_version),
    ).fetchone()


def get_current_version(conn: sqlite3.Connection, person_id: str) -> sqlite3.Row | None:
    """The most recently published version for a person."""
    return conn.execute(
        "SELECT * FROM catalog_versions WHERE person_id=? "
        "ORDER BY published_at DESC, rowid DESC LIMIT 1",
        (person_id,),
    ).fetchone()


def get_assets(conn: sqlite3.Connection, person_id: str, catalog_version: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM assets WHERE person_id=? AND catalog_version=? ORDER BY asset_id",
        (person_id, catalog_version),
    ).fetchall()


def get_asset(
    conn: sqlite3.Connection, person_id: str, catalog_version: str, asset_id: str
) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM assets WHERE person_id=? AND catalog_version=? AND asset_id=?",
        (person_id, catalog_version, asset_id),
    ).fetchone()


def parse_measurements_json(raw: str | None) -> dict:
    if not raw:
        return {}
    try:
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def list_persons(conn: sqlite3.Connection) -> list[dict]:
    """List each published person with their latest catalog_version, display_name, measurements, and garment count."""
    person_rows = conn.execute(
        "SELECT DISTINCT person_id FROM catalog_versions ORDER BY person_id"
    ).fetchall()
    result: list[dict] = []
    for p in person_rows:
        pid = p["person_id"]
        ver = get_current_version(conn, pid)
        if ver is None:
            continue
        assets = get_assets(conn, pid, ver["catalog_version"])
        garment_count = sum(
            1 for a in assets if a["asset_type"] == "garment" and bool(a["available"])
        )
        person_asset = next((a for a in assets if a["asset_type"] == "person"), None)
        ver_display = (ver["display_name"] if "display_name" in ver.keys() else "") or ""
        asset_display = (person_asset["display_name"] if person_asset is not None else None) or ""
        display_name = ver_display.strip() or asset_display.strip() or pid
        measurements = parse_measurements_json(
            ver["body_measurements"] if "body_measurements" in ver.keys() else "{}"
        )
        result.append(
            {
                "person_id": pid,
                "display_name": display_name,
                "catalog_version": ver["catalog_version"],
                "pose_id": ver["pose_id"],
                "published_at": ver["published_at"],
                "garment_count": garment_count,
                "body_measurements": measurements,
                "person_source": (person_asset["source"] if person_asset is not None else "") or "",
            }
        )
    return result
