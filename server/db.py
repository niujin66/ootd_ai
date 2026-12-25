"""SQLite persistence for the OOTD AI backend (task 4 + P1-1 multi-person + V2 B2B2C).

Stores published catalog versions and their assets alongside V2 B2B2C tables
(merchants, merchant_products, body_presets, user_preferences).  Asset files
themselves live under the configured assets root; the database records the
storage directory and per-asset SHA-256/size so file serving never joins
arbitrary user paths.
"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any

CATALOG_SOURCES = ("personal", "merchant")
MERCHANT_STATUSES = ("active", "suspended")
LISTING_STATUSES = ("draft", "published", "offline")
PRESET_KINDS = ("standard", "personal")
WARM_SENSITIVITIES = ("cold", "normal", "hot")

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
    catalog_source  TEXT NOT NULL DEFAULT 'personal',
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
CREATE TABLE IF NOT EXISTS merchants (
    merchant_id   TEXT PRIMARY KEY,
    shop_name     TEXT NOT NULL,
    contact_hint  TEXT NOT NULL DEFAULT '',
    status        TEXT NOT NULL DEFAULT 'active',
    created_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS merchant_products (
    product_id       TEXT PRIMARY KEY,
    merchant_id      TEXT NOT NULL,
    person_id        TEXT NOT NULL,
    catalog_version  TEXT NOT NULL,
    asset_id         TEXT NOT NULL,
    brand            TEXT NOT NULL DEFAULT '',
    price_cents      INTEGER NOT NULL DEFAULT 0,
    currency         TEXT NOT NULL DEFAULT 'CNY',
    fabric           TEXT NOT NULL DEFAULT '',
    care_tip         TEXT NOT NULL DEFAULT '',
    style_tip        TEXT NOT NULL DEFAULT '',
    size_chart_json  TEXT NOT NULL DEFAULT '{}',
    listing_status   TEXT NOT NULL DEFAULT 'draft',
    tryon_count      INTEGER NOT NULL DEFAULT 0,
    updated_at       TEXT NOT NULL,
    FOREIGN KEY (merchant_id) REFERENCES merchants(merchant_id),
    FOREIGN KEY (person_id, catalog_version, asset_id)
        REFERENCES assets(person_id, catalog_version, asset_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS body_presets (
    preset_id         TEXT PRIMARY KEY,
    preset_kind       TEXT NOT NULL,
    display_name      TEXT NOT NULL,
    height_cm         REAL NOT NULL,
    weight_kg         REAL NOT NULL,
    chest_cm          REAL NOT NULL,
    waist_cm          REAL NOT NULL,
    hip_cm            REAL NOT NULL,
    shoulder_cm       REAL NOT NULL DEFAULT 44.0,
    body_person_id    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS user_preferences (
    user_key          TEXT PRIMARY KEY,
    preferred_colors  TEXT NOT NULL DEFAULT '[]',
    avoid_colors      TEXT NOT NULL DEFAULT '[]',
    preferred_styles  TEXT NOT NULL DEFAULT '[]',
    warm_sensitivity  TEXT NOT NULL DEFAULT 'normal',
    liked_outfits     TEXT NOT NULL DEFAULT '[]',
    updated_at        TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS outfit_shares (
    share_id         TEXT PRIMARY KEY,
    person_id        TEXT NOT NULL,
    catalog_version  TEXT NOT NULL,
    garment_ids_json TEXT NOT NULL,
    title            TEXT NOT NULL DEFAULT '',
    reason           TEXT NOT NULL DEFAULT '',
    weather_json     TEXT NOT NULL DEFAULT '{}',
    created_at       TEXT NOT NULL,
    expires_at       TEXT NOT NULL,
    FOREIGN KEY (person_id, catalog_version)
        REFERENCES catalog_versions(person_id, catalog_version) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS product_tryon_events (
    event_id         TEXT PRIMARY KEY,
    product_id       TEXT NOT NULL,
    created_at       TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS auth_users (
    user_id              TEXT PRIMARY KEY,
    account_norm         TEXT NOT NULL UNIQUE,
    account_display      TEXT NOT NULL,
    account_type         TEXT NOT NULL DEFAULT 'username',
    display_name         TEXT NOT NULL DEFAULT '',
    role                 TEXT NOT NULL DEFAULT 'consumer',
    merchant_id          TEXT,
    password_hash        TEXT NOT NULL,
    password_updated_at  TEXT NOT NULL,
    mfa_enabled          INTEGER NOT NULL DEFAULT 0,
    mfa_totp_secret      TEXT NOT NULL DEFAULT '',
    mfa_pending_secret   TEXT NOT NULL DEFAULT '',
    mfa_last_totp_step   INTEGER NOT NULL DEFAULT 0,
    status               TEXT NOT NULL DEFAULT 'active',
    failed_login_count   INTEGER NOT NULL DEFAULT 0,
    lockout_until        REAL NOT NULL DEFAULT 0.0,
    privacy_json         TEXT NOT NULL DEFAULT '{}',
    created_at           TEXT NOT NULL,
    updated_at           TEXT NOT NULL,
    last_login_at        TEXT
);
CREATE TABLE IF NOT EXISTS auth_sessions (
    session_id          TEXT PRIMARY KEY,
    family_id           TEXT NOT NULL,
    user_id             TEXT NOT NULL,
    access_token_hash   TEXT NOT NULL UNIQUE,
    refresh_token_hash  TEXT NOT NULL UNIQUE,
    device_label        TEXT NOT NULL DEFAULT '未知设备',
    client_type         TEXT NOT NULL DEFAULT 'web',
    ip_masked           TEXT NOT NULL DEFAULT '',
    created_at          TEXT NOT NULL,
    last_seen_at        TEXT NOT NULL,
    last_seen_ts        REAL NOT NULL DEFAULT 0.0,
    access_expires_at   REAL NOT NULL,
    refresh_expires_at  REAL NOT NULL,
    revoked_at          TEXT,
    revoke_reason       TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (user_id) REFERENCES auth_users(user_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS auth_refresh_history (
    refresh_token_hash  TEXT PRIMARY KEY,
    session_id          TEXT NOT NULL,
    family_id           TEXT NOT NULL,
    user_id             TEXT NOT NULL,
    rotated_at          TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES auth_users(user_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS auth_mfa_challenges (
    challenge_hash  TEXT PRIMARY KEY,
    user_id         TEXT NOT NULL,
    device_label    TEXT NOT NULL DEFAULT '',
    client_type     TEXT NOT NULL DEFAULT 'web',
    ip_masked       TEXT NOT NULL DEFAULT '',
    use_cookie      INTEGER NOT NULL DEFAULT 0,
    attempts        INTEGER NOT NULL DEFAULT 0,
    expires_at      REAL NOT NULL,
    created_at      TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES auth_users(user_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS auth_recovery_codes (
    code_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     TEXT NOT NULL,
    code_hash   TEXT NOT NULL,
    used_at     TEXT,
    created_at  TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES auth_users(user_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS auth_login_attempts (
    attempt_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    account_norm  TEXT NOT NULL,
    ip_hash       TEXT NOT NULL,
    succeeded     INTEGER NOT NULL DEFAULT 0,
    created_ts    REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS auth_security_events (
    event_id       TEXT PRIMARY KEY,
    user_id        TEXT,
    event_type     TEXT NOT NULL,
    severity       TEXT NOT NULL DEFAULT 'info',
    summary        TEXT NOT NULL,
    device_label   TEXT NOT NULL DEFAULT '',
    ip_masked      TEXT NOT NULL DEFAULT '',
    metadata_json  TEXT NOT NULL DEFAULT '{}',
    created_at     TEXT NOT NULL
);
"""

# Indexes created AFTER column migrations so legacy V5 DBs lacking
# ``assets.catalog_source`` upgrade cleanly without OperationalError.
POST_MIGRATION_INDEXES = """
CREATE INDEX IF NOT EXISTS idx_assets_person_ver_source
    ON assets(person_id, catalog_version, catalog_source);
CREATE INDEX IF NOT EXISTS idx_merchant_products_status_merchant
    ON merchant_products(listing_status, merchant_id);
CREATE INDEX IF NOT EXISTS idx_merchant_products_asset_ref
    ON merchant_products(person_id, catalog_version, asset_id);
CREATE INDEX IF NOT EXISTS idx_auth_sessions_user_revoked
    ON auth_sessions(user_id, revoked_at);
CREATE INDEX IF NOT EXISTS idx_auth_sessions_family
    ON auth_sessions(family_id);
CREATE INDEX IF NOT EXISTS idx_auth_refresh_history_family
    ON auth_refresh_history(family_id);
CREATE INDEX IF NOT EXISTS idx_auth_login_attempts_acct_ts
    ON auth_login_attempts(account_norm, created_ts);
CREATE INDEX IF NOT EXISTS idx_auth_login_attempts_ip_ts
    ON auth_login_attempts(ip_hash, created_ts);
CREATE INDEX IF NOT EXISTS idx_auth_security_events_user_created
    ON auth_security_events(user_id, created_at);
"""

_VERSION_MIGRATION_COLUMNS = (
    ("display_name", "TEXT NOT NULL DEFAULT ''"),
    ("body_measurements", "TEXT NOT NULL DEFAULT '{}'"),
)

_ASSET_MIGRATION_COLUMNS = (
    ("slot", "TEXT NOT NULL DEFAULT 'inner_top'"),
    ("layer", "INTEGER NOT NULL DEFAULT 1"),
    ("covers_slots", "TEXT NOT NULL DEFAULT '[]'"),
    ("catalog_source", "TEXT NOT NULL DEFAULT 'personal'"),
)


def _utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def normalize_catalog_source(value: str | None) -> str:
    """Validate and normalize ``catalog_source`` ('personal' | 'merchant')."""
    cleaned = (value or "personal").strip().lower()
    if cleaned not in CATALOG_SOURCES:
        raise ValueError(
            f"不支持的 catalog_source：{value!r}（允许 {'/'.join(CATALOG_SOURCES)}）"
        )
    return cleaned


def _parse_json_dict(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def _parse_json_list(raw: str | None) -> list[Any]:
    if not raw:
        return []
    try:
        obj = json.loads(raw)
        return obj if isinstance(obj, list) else []
    except Exception:
        return []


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

    conn.executescript(POST_MIGRATION_INDEXES)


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


def get_assets(
    conn: sqlite3.Connection,
    person_id: str,
    catalog_version: str,
    *,
    catalog_source: str | None = None,
) -> list[sqlite3.Row]:
    if catalog_source is not None:
        source_val = normalize_catalog_source(catalog_source)
        return conn.execute(
            "SELECT * FROM assets WHERE person_id=? AND catalog_version=? AND catalog_source=? "
            "ORDER BY asset_id",
            (person_id, catalog_version, source_val),
        ).fetchall()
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
    return _parse_json_dict(raw)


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


# ---------------------------------------------------------------------------
# V2 B2B2C helpers: merchants, merchant_products, body_presets, preferences
# ---------------------------------------------------------------------------


def upsert_merchant(
    conn: sqlite3.Connection,
    *,
    merchant_id: str,
    shop_name: str,
    contact_hint: str = "",
    status: str = "active",
    created_at: str | None = None,
) -> dict[str, Any]:
    mid = (merchant_id or "").strip()
    sname = (shop_name or "").strip()
    if not mid:
        raise ValueError("merchant_id 不能为空")
    if not sname:
        raise ValueError("shop_name 不能为空")
    if status not in MERCHANT_STATUSES:
        raise ValueError(f"无效商家状态：{status!r}")
    ts = created_at or _utc_now()
    conn.execute(
        "INSERT INTO merchants (merchant_id, shop_name, contact_hint, status, created_at) "
        "VALUES (?, ?, ?, ?, ?) "
        "ON CONFLICT(merchant_id) DO UPDATE SET "
        "shop_name=excluded.shop_name, contact_hint=excluded.contact_hint, status=excluded.status",
        (mid, sname, (contact_hint or "").strip(), status, ts),
    )
    row = get_merchant(conn, mid)
    assert row is not None
    return row


def get_merchant(conn: sqlite3.Connection, merchant_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM merchants WHERE merchant_id=?", (merchant_id,)
    ).fetchone()
    return dict(row) if row is not None else None


def list_merchants(conn: sqlite3.Connection, *, status: str | None = None) -> list[dict[str, Any]]:
    if status is not None:
        rows = conn.execute(
            "SELECT * FROM merchants WHERE status=? ORDER BY merchant_id", (status,)
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM merchants ORDER BY merchant_id").fetchall()
    return [dict(r) for r in rows]


def _hydrate_merchant_product(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["size_chart"] = _parse_json_dict(data.get("size_chart_json"))
    if "tags" in data and isinstance(data["tags"], str):
        data["tags"] = _parse_json_list(data["tags"])
    if "covers_slots" in data and isinstance(data["covers_slots"], str):
        data["covers_slots"] = _parse_json_list(data["covers_slots"])
    if "available" in data:
        data["available"] = bool(data["available"])
    return data


def upsert_merchant_product(
    conn: sqlite3.Connection,
    *,
    product_id: str,
    merchant_id: str,
    person_id: str,
    catalog_version: str,
    asset_id: str,
    brand: str = "",
    price_cents: int = 0,
    currency: str = "CNY",
    fabric: str = "",
    care_tip: str = "",
    style_tip: str = "",
    size_chart: dict[str, Any] | None = None,
    listing_status: str = "draft",
    tryon_count: int | None = None,
    updated_at: str | None = None,
) -> dict[str, Any]:
    """Create or update a merchant SKU, enforcing strict cross-catalog isolation."""
    pid = (product_id or "").strip()
    mid = (merchant_id or "").strip()
    if not pid:
        raise ValueError("product_id 不能为空")
    if not mid:
        raise ValueError("merchant_id 不能为空")
    if listing_status not in LISTING_STATUSES:
        raise ValueError(f"无效商品上架状态：{listing_status!r}")
    if isinstance(price_cents, bool) or not isinstance(price_cents, int) or price_cents < 0:
        raise ValueError("price_cents 必须为非负整数（单位：分）")

    asset = get_asset(conn, person_id, catalog_version, asset_id)
    if asset is None:
        raise LookupError(f"关联资产不存在：{person_id}/{catalog_version}/{asset_id}")
    if asset["asset_type"] != "garment":
        raise ValueError("商家商品只能关联 garment 成衣资产，不能关联 person 人台")
    asset_source = (
        asset["catalog_source"] if "catalog_source" in asset.keys() else "personal"
    )
    if asset_source != "merchant":
        raise ValueError(
            f"跨目录隔离拦截：资产 {asset_id} 属于 personal 个人衣橱，不能登记为商家商品"
        )

    chart_obj = size_chart if isinstance(size_chart, dict) else {}
    chart_json = json.dumps(chart_obj, ensure_ascii=False)
    ts = updated_at or _utc_now()
    existing = conn.execute(
        "SELECT tryon_count FROM merchant_products WHERE product_id=?", (pid,)
    ).fetchone()
    eff_tryon = (
        int(tryon_count)
        if tryon_count is not None
        else (int(existing["tryon_count"]) if existing is not None else 0)
    )
    conn.execute(
        "INSERT INTO merchant_products ("
        "  product_id, merchant_id, person_id, catalog_version, asset_id,"
        "  brand, price_cents, currency, fabric, care_tip, style_tip,"
        "  size_chart_json, listing_status, tryon_count, updated_at"
        ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(product_id) DO UPDATE SET "
        "  merchant_id=excluded.merchant_id, person_id=excluded.person_id,"
        "  catalog_version=excluded.catalog_version, asset_id=excluded.asset_id,"
        "  brand=excluded.brand, price_cents=excluded.price_cents, currency=excluded.currency,"
        "  fabric=excluded.fabric, care_tip=excluded.care_tip, style_tip=excluded.style_tip,"
        "  size_chart_json=excluded.size_chart_json, listing_status=excluded.listing_status,"
        "  tryon_count=excluded.tryon_count, updated_at=excluded.updated_at",
        (
            pid,
            mid,
            person_id,
            catalog_version,
            asset_id,
            (brand or "").strip(),
            price_cents,
            (currency or "CNY").strip().upper(),
            (fabric or "").strip(),
            (care_tip or "").strip(),
            (style_tip or "").strip(),
            chart_json,
            listing_status,
            eff_tryon,
            ts,
        ),
    )
    row = get_merchant_product(conn, pid)
    assert row is not None
    return row


def get_merchant_product(conn: sqlite3.Connection, product_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT mp.*, m.shop_name, a.display_name, a.slot, a.layer, a.covers_slots,"
        "       a.tags, a.available, a.catalog_source, a.relative_file, a.size_bytes, a.sha256 "
        "FROM merchant_products mp "
        "JOIN merchants m ON m.merchant_id = mp.merchant_id "
        "JOIN assets a ON a.person_id = mp.person_id "
        "             AND a.catalog_version = mp.catalog_version "
        "             AND a.asset_id = mp.asset_id "
        "WHERE mp.product_id = ?",
        (product_id,),
    ).fetchone()
    return _hydrate_merchant_product(row) if row is not None else None


def list_merchant_products(
    conn: sqlite3.Connection,
    *,
    merchant_id: str | None = None,
    listing_status: str | None = None,
    slot: str | None = None,
    person_id: str | None = None,
) -> list[dict[str, Any]]:
    clauses = ["a.catalog_source = 'merchant'", "a.asset_type = 'garment'"]
    params: list[Any] = []
    if merchant_id is not None:
        clauses.append("mp.merchant_id = ?")
        params.append(merchant_id)
    if listing_status is not None:
        clauses.append("mp.listing_status = ?")
        params.append(listing_status)
    if slot is not None:
        clauses.append("a.slot = ?")
        params.append(slot)
    if person_id is not None:
        clauses.append("mp.person_id = ?")
        params.append(person_id)
    sql = (
        "SELECT mp.*, m.shop_name, a.display_name, a.slot, a.layer, a.covers_slots,"
        "       a.tags, a.available, a.catalog_source, a.relative_file, a.size_bytes, a.sha256 "
        "FROM merchant_products mp "
        "JOIN merchants m ON m.merchant_id = mp.merchant_id "
        "JOIN assets a ON a.person_id = mp.person_id "
        "             AND a.catalog_version = mp.catalog_version "
        "             AND a.asset_id = mp.asset_id "
        f"WHERE {' AND '.join(clauses)} "
        "ORDER BY mp.updated_at DESC, mp.product_id ASC"
    )
    return [_hydrate_merchant_product(r) for r in conn.execute(sql, params).fetchall()]


def search_store_products(
    conn: sqlite3.Connection,
    *,
    slot: str | None = None,
    style: str | None = None,
    keyword: str | None = None,
    min_price_cents: int | None = None,
    max_price_cents: int | None = None,
    merchant_id: str | None = None,
    person_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    """Search consumer-visible published merchant SKUs with pagination."""
    clauses = [
        "mp.listing_status = 'published'",
        "m.status = 'active'",
        "a.catalog_source = 'merchant'",
        "a.asset_type = 'garment'",
        "a.available = 1",
    ]
    params: list[Any] = []
    if slot:
        clauses.append("a.slot = ?")
        params.append(slot.strip())
    if merchant_id:
        clauses.append("mp.merchant_id = ?")
        params.append(merchant_id.strip())
    if person_id:
        clauses.append("mp.person_id = ?")
        params.append(person_id.strip())
    if min_price_cents is not None:
        clauses.append("mp.price_cents >= ?")
        params.append(int(min_price_cents))
    if max_price_cents is not None:
        clauses.append("mp.price_cents <= ?")
        params.append(int(max_price_cents))
    if style:
        st_like = f"%{style.strip().lower()}%"
        clauses.append("(LOWER(a.tags) LIKE ? OR LOWER(mp.style_tip) LIKE ?)")
        params.extend([st_like, st_like])
    if keyword:
        kw_like = f"%{keyword.strip().lower()}%"
        clauses.append(
            "(LOWER(COALESCE(a.display_name, '')) LIKE ? "
            "OR LOWER(mp.brand) LIKE ? "
            "OR LOWER(mp.fabric) LIKE ? "
            "OR LOWER(m.shop_name) LIKE ? "
            "OR LOWER(a.tags) LIKE ?)"
        )
        params.extend([kw_like, kw_like, kw_like, kw_like, kw_like])

    where_sql = " AND ".join(clauses)
    base_from = (
        "FROM merchant_products mp "
        "JOIN merchants m ON m.merchant_id = mp.merchant_id "
        "JOIN assets a ON a.person_id = mp.person_id "
        "             AND a.catalog_version = mp.catalog_version "
        "             AND a.asset_id = mp.asset_id "
        f"WHERE {where_sql}"
    )
    total = int(conn.execute(f"SELECT COUNT(*) {base_from}", params).fetchone()[0])
    rows = conn.execute(
        "SELECT mp.*, m.shop_name, a.display_name, a.slot, a.layer, a.covers_slots,"
        "       a.tags, a.available, a.catalog_source, a.relative_file, a.size_bytes, a.sha256 "
        f"{base_from} "
        "ORDER BY mp.updated_at DESC, mp.product_id ASC "
        "LIMIT ? OFFSET ?",
        [*params, max(1, min(int(limit), 100)), max(0, int(offset))],
    ).fetchall()
    return [_hydrate_merchant_product(r) for r in rows], total


def update_merchant_product(
    conn: sqlite3.Connection,
    product_id: str,
    *,
    brand: str | None = None,
    price_cents: int | None = None,
    currency: str | None = None,
    fabric: str | None = None,
    care_tip: str | None = None,
    style_tip: str | None = None,
    size_chart: dict[str, Any] | None = None,
    listing_status: str | None = None,
    updated_at: str | None = None,
) -> dict[str, Any] | None:
    """Partially update editable fields on an existing merchant SKU."""
    existing = conn.execute(
        "SELECT product_id FROM merchant_products WHERE product_id = ?", (product_id,)
    ).fetchone()
    if existing is None:
        return None

    sets: list[str] = []
    params: list[Any] = []
    if brand is not None:
        sets.append("brand = ?")
        params.append(brand.strip())
    if price_cents is not None:
        if isinstance(price_cents, bool) or not isinstance(price_cents, int) or price_cents < 0:
            raise ValueError("price_cents 必须为非负整数（单位：分）")
        sets.append("price_cents = ?")
        params.append(price_cents)
    if currency is not None:
        cleaned_cur = currency.strip().upper()
        if not cleaned_cur:
            raise ValueError("currency 不能为空")
        sets.append("currency = ?")
        params.append(cleaned_cur)
    if fabric is not None:
        sets.append("fabric = ?")
        params.append(fabric.strip())
    if care_tip is not None:
        sets.append("care_tip = ?")
        params.append(care_tip.strip())
    if style_tip is not None:
        sets.append("style_tip = ?")
        params.append(style_tip.strip())
    if size_chart is not None:
        if not isinstance(size_chart, dict):
            raise ValueError("size_chart 必须是 JSON 对象")
        sets.append("size_chart_json = ?")
        params.append(json.dumps(size_chart, ensure_ascii=False))
    if listing_status is not None:
        if listing_status not in LISTING_STATUSES:
            raise ValueError(f"无效商品上架状态：{listing_status!r}")
        sets.append("listing_status = ?")
        params.append(listing_status)

    if sets:
        sets.append("updated_at = ?")
        params.append(updated_at or _utc_now())
        params.append(product_id)
        conn.execute(
            f"UPDATE merchant_products SET {', '.join(sets)} WHERE product_id = ?",
            params,
        )
    return get_merchant_product(conn, product_id)


def increment_product_tryon_count(
    conn: sqlite3.Connection,
    product_id: str,
    *,
    event_id: str | None = None,
) -> tuple[int | None, bool]:
    """Atomically increment try-on count for a published merchant SKU.

    When ``event_id`` is provided, repeated calls with the same event ID are
    deduplicated idempotently and return ``(current_count, True)``.
    """
    clean_event = (event_id or "").strip() or None
    row_pub = conn.execute(
        "SELECT tryon_count FROM merchant_products WHERE product_id = ? AND listing_status = 'published'",
        (product_id,),
    ).fetchone()
    if row_pub is None:
        return None, False

    if clean_event is not None:
        cur_ev = conn.execute(
            "INSERT OR IGNORE INTO product_tryon_events (event_id, product_id, created_at) "
            "VALUES (?, ?, ?)",
            (clean_event, product_id, _utc_now()),
        )
        if cur_ev.rowcount == 0:
            return int(row_pub["tryon_count"]), True

    conn.execute(
        "UPDATE merchant_products SET tryon_count = tryon_count + 1 "
        "WHERE product_id = ? AND listing_status = 'published'",
        (product_id,),
    )
    row = conn.execute(
        "SELECT tryon_count FROM merchant_products WHERE product_id = ?", (product_id,)
    ).fetchone()
    return (int(row["tryon_count"]) if row is not None else None), False


def get_merchant_overview(
    conn: sqlite3.Connection,
    *,
    merchant_id: str | None = None,
) -> dict[str, Any]:
    """Return lightweight dashboard counters for the merchant workbench."""
    clauses = ["a.catalog_source = 'merchant'", "a.asset_type = 'garment'"]
    params: list[Any] = []
    if merchant_id:
        clauses.append("mp.merchant_id = ?")
        params.append(merchant_id.strip())
    where_sql = " AND ".join(clauses)

    agg = conn.execute(
        "SELECT "
        "  COUNT(*) AS total_products, "
        "  SUM(CASE WHEN mp.listing_status = 'published' THEN 1 ELSE 0 END) AS published_products, "
        "  SUM(CASE WHEN mp.listing_status = 'draft' THEN 1 ELSE 0 END) AS draft_products, "
        "  SUM(CASE WHEN mp.listing_status = 'offline' THEN 1 ELSE 0 END) AS offline_products, "
        "  COALESCE(SUM(mp.tryon_count), 0) AS total_tryon_count "
        "FROM merchant_products mp "
        "JOIN assets a ON a.person_id = mp.person_id "
        "             AND a.catalog_version = mp.catalog_version "
        "             AND a.asset_id = mp.asset_id "
        f"WHERE {where_sql}",
        params,
    ).fetchone()

    slot_rows = conn.execute(
        "SELECT a.slot, COUNT(*) AS cnt "
        "FROM merchant_products mp "
        "JOIN assets a ON a.person_id = mp.person_id "
        "             AND a.catalog_version = mp.catalog_version "
        "             AND a.asset_id = mp.asset_id "
        f"WHERE {where_sql} "
        "GROUP BY a.slot",
        params,
    ).fetchall()
    by_slot = {"inner_top": 0, "bottom": 0, "outerwear": 0}
    for row in slot_rows:
        by_slot[str(row["slot"])] = int(row["cnt"])

    merchants_count = int(
        conn.execute(
            "SELECT COUNT(*) FROM merchants" + (" WHERE merchant_id = ?" if merchant_id else ""),
            [merchant_id.strip()] if merchant_id else [],
        ).fetchone()[0]
    )
    return {
        "merchant_id": merchant_id.strip() if merchant_id else None,
        "merchants_count": merchants_count,
        "total_products": int(agg["total_products"] or 0),
        "published_products": int(agg["published_products"] or 0),
        "draft_products": int(agg["draft_products"] or 0),
        "offline_products": int(agg["offline_products"] or 0),
        "total_tryon_count": int(agg["total_tryon_count"] or 0),
        "by_slot": by_slot,
    }


def upsert_body_preset(
    conn: sqlite3.Connection,
    *,
    preset_id: str,
    preset_kind: str,
    display_name: str,
    height_cm: float,
    weight_kg: float,
    chest_cm: float,
    waist_cm: float,
    hip_cm: float,
    shoulder_cm: float = 44.0,
    body_person_id: str,
) -> dict[str, Any]:
    pid = (preset_id or "").strip()
    if not pid:
        raise ValueError("preset_id 不能为空")
    if preset_kind not in PRESET_KINDS:
        raise ValueError(f"无效 preset_kind：{preset_kind!r}")
    if not (display_name or "").strip():
        raise ValueError("display_name 不能为空")
    if not (body_person_id or "").strip():
        raise ValueError("body_person_id 不能为空")
    conn.execute(
        "INSERT INTO body_presets ("
        "  preset_id, preset_kind, display_name, height_cm, weight_kg,"
        "  chest_cm, waist_cm, hip_cm, shoulder_cm, body_person_id"
        ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(preset_id) DO UPDATE SET "
        "  preset_kind=excluded.preset_kind, display_name=excluded.display_name,"
        "  height_cm=excluded.height_cm, weight_kg=excluded.weight_kg,"
        "  chest_cm=excluded.chest_cm, waist_cm=excluded.waist_cm,"
        "  hip_cm=excluded.hip_cm, shoulder_cm=excluded.shoulder_cm,"
        "  body_person_id=excluded.body_person_id",
        (
            pid,
            preset_kind,
            display_name.strip(),
            float(height_cm),
            float(weight_kg),
            float(chest_cm),
            float(waist_cm),
            float(hip_cm),
            float(shoulder_cm),
            body_person_id.strip(),
        ),
    )
    row = get_body_preset(conn, pid)
    assert row is not None
    return row


def get_body_preset(conn: sqlite3.Connection, preset_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM body_presets WHERE preset_id=?", (preset_id,)
    ).fetchone()
    return dict(row) if row is not None else None


def list_body_presets(
    conn: sqlite3.Connection, *, preset_kind: str | None = None
) -> list[dict[str, Any]]:
    if preset_kind is not None:
        rows = conn.execute(
            "SELECT * FROM body_presets WHERE preset_kind=? ORDER BY height_cm ASC, preset_id ASC",
            (preset_kind,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM body_presets ORDER BY preset_kind DESC, height_cm ASC, preset_id ASC"
        ).fetchall()
    return [dict(r) for r in rows]


def upsert_user_preferences(
    conn: sqlite3.Connection,
    *,
    user_key: str,
    preferred_colors: list[str] | None = None,
    avoid_colors: list[str] | None = None,
    preferred_styles: list[str] | None = None,
    warm_sensitivity: str = "normal",
    liked_outfits: list[Any] | None = None,
    updated_at: str | None = None,
) -> dict[str, Any]:
    ukey = (user_key or "").strip()
    if not ukey:
        raise ValueError("user_key 不能为空")
    if warm_sensitivity not in WARM_SENSITIVITIES:
        raise ValueError(f"无效 warm_sensitivity：{warm_sensitivity!r}")
    ts = updated_at or _utc_now()
    conn.execute(
        "INSERT INTO user_preferences ("
        "  user_key, preferred_colors, avoid_colors, preferred_styles,"
        "  warm_sensitivity, liked_outfits, updated_at"
        ") VALUES (?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(user_key) DO UPDATE SET "
        "  preferred_colors=excluded.preferred_colors,"
        "  avoid_colors=excluded.avoid_colors,"
        "  preferred_styles=excluded.preferred_styles,"
        "  warm_sensitivity=excluded.warm_sensitivity,"
        "  liked_outfits=excluded.liked_outfits,"
        "  updated_at=excluded.updated_at",
        (
            ukey,
            json.dumps(list(preferred_colors or []), ensure_ascii=False),
            json.dumps(list(avoid_colors or []), ensure_ascii=False),
            json.dumps(list(preferred_styles or []), ensure_ascii=False),
            warm_sensitivity,
            json.dumps(list(liked_outfits or []), ensure_ascii=False),
            ts,
        ),
    )
    row = get_user_preferences(conn, ukey)
    assert row is not None
    return row


def get_user_preferences(conn: sqlite3.Connection, user_key: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM user_preferences WHERE user_key=?", (user_key,)
    ).fetchone()
    if row is None:
        return None
    return {
        "user_key": row["user_key"],
        "preferred_colors": _parse_json_list(row["preferred_colors"]),
        "avoid_colors": _parse_json_list(row["avoid_colors"]),
        "preferred_styles": _parse_json_list(row["preferred_styles"]),
        "warm_sensitivity": row["warm_sensitivity"],
        "liked_outfits": _parse_json_list(row["liked_outfits"]),
        "updated_at": row["updated_at"],
    }


def delete_user_preferences(conn: sqlite3.Connection, user_key: str) -> bool:
    cur = conn.execute("DELETE FROM user_preferences WHERE user_key=?", (user_key,))
    return cur.rowcount > 0


def create_outfit_share(
    conn: sqlite3.Connection,
    *,
    share_id: str,
    person_id: str,
    catalog_version: str,
    garment_ids: list[str],
    title: str = "",
    reason: str = "",
    weather_context: dict[str, Any] | None = None,
    ttl_hours: int = 168,
) -> dict[str, Any]:
    """Persist an opaque read-only outfit share snapshot (no private body/user fields)."""
    now_ts = time.time()
    created_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ts))
    expires_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ts + max(1, int(ttl_hours)) * 3600))
    conn.execute(
        "INSERT INTO outfit_shares ("
        "  share_id, person_id, catalog_version, garment_ids_json,"
        "  title, reason, weather_json, created_at, expires_at"
        ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            share_id,
            person_id,
            catalog_version,
            json.dumps(list(garment_ids), ensure_ascii=False),
            (title or "").strip(),
            (reason or "").strip(),
            json.dumps(weather_context if isinstance(weather_context, dict) else {}, ensure_ascii=False),
            created_at,
            expires_at,
        ),
    )
    row = get_outfit_share(conn, share_id)
    assert row is not None
    return row


def get_outfit_share(conn: sqlite3.Connection, share_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM outfit_shares WHERE share_id=?", (share_id,)
    ).fetchone()
    if row is None:
        return None
    return {
        "share_id": row["share_id"],
        "person_id": row["person_id"],
        "catalog_version": row["catalog_version"],
        "garment_ids": _parse_json_list(row["garment_ids_json"]),
        "title": row["title"],
        "reason": row["reason"],
        "weather_context": _parse_json_dict(row["weather_json"]) or None,
        "created_at": row["created_at"],
        "expires_at": row["expires_at"],
    }


def delete_outfit_share(conn: sqlite3.Connection, share_id: str) -> bool:
    cur = conn.execute("DELETE FROM outfit_shares WHERE share_id=?", (share_id,))
    return cur.rowcount > 0


def delete_person_data(conn: sqlite3.Connection, person_id: str) -> tuple[int, list[str]]:
    """Delete all catalog versions, assets, and presets for a custom person_id.

    Returns ``(deleted_versions_count, storage_dirs_to_cleanup)``.
    """
    rows = conn.execute(
        "SELECT storage_dir FROM catalog_versions WHERE person_id=?", (person_id,)
    ).fetchall()
    storage_dirs = [str(r["storage_dir"]) for r in rows if r["storage_dir"]]
    conn.execute("DELETE FROM outfit_shares WHERE person_id=?", (person_id,))
    conn.execute("DELETE FROM merchant_products WHERE person_id=?", (person_id,))
    conn.execute("DELETE FROM assets WHERE person_id=?", (person_id,))
    cur = conn.execute("DELETE FROM catalog_versions WHERE person_id=?", (person_id,))
    conn.execute("DELETE FROM body_presets WHERE preset_id=? OR body_person_id=?", (person_id, person_id))
    return int(cur.rowcount), storage_dirs
