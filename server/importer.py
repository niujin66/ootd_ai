"""Whole-package transactional import (task 4).

A package must pass automatic validation first.  Publishing is all-or-nothing:
a failed import leaves the previously published versions untouched.  Repeating
the same version with identical content is a no-op; the same version with
different content is rejected and a new version number is required.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import shutil
import tempfile
import time
from pathlib import Path

import db
from asset_validation import (
    ALLOWED_ASSET_TYPES,
    ALLOWED_GARMENT_SLOTS,
    SUPPORTED_SCHEMA_VERSION,
    _check_geometry,
    _inspect_glb_container,
    _load_glb,
    validate_package,
)

MAX_UPLOAD_GLB_BYTES = 50 * 1024 * 1024
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


class PackageInvalidError(Exception):
    """The package failed automatic validation; nothing was published."""


class VersionConflictError(Exception):
    """The version already exists with different content; publish a new version."""


class ImportResult:
    def __init__(self, published=False, reused=False, person_id=None, catalog_version=None, storage_dir=None):
        self.published = published
        self.reused = reused
        self.person_id = person_id
        self.catalog_version = catalog_version
        self.storage_dir = storage_dir


def _content_digest(report) -> str:
    """Content identity: canonical manifest + per-asset file hashes."""
    digest = hashlib.sha256()
    digest.update(
        json.dumps(report.manifest, sort_keys=True, ensure_ascii=False).encode("utf-8")
    )
    for asset in sorted(report.assets, key=lambda item: item.get("relative_file") or ""):
        relative = asset.get("relative_file")
        sha256 = asset.get("sha256")
        if relative and sha256:
            digest.update(relative.encode("utf-8"))
            digest.update(sha256.encode("ascii"))
    return digest.hexdigest()


def _asset_meta(manifest: dict, record: dict) -> dict:
    """Merge the validation record with the manifest entry for one asset."""
    entry = next(
        (item for item in manifest["assets"] if item.get("asset_id") == record.get("asset_id")),
        {},
    )
    asset_type = record.get("asset_type") or entry.get("asset_type") or ""
    tags = entry.get("tags")
    if asset_type == "person":
        slot = "body"
        layer = 0
        covers_slots: list[str] = []
        catalog_source = "personal"
    else:
        slot = entry.get("slot") or "inner_top"
        default_layer = 2 if slot == "outerwear" else 1
        layer = entry.get("layer") if isinstance(entry.get("layer"), int) else default_layer
        default_covers = ["inner_top"] if slot == "outerwear" else []
        raw_covers = entry.get("covers_slots")
        covers_slots = raw_covers if isinstance(raw_covers, list) else default_covers
        catalog_source = db.normalize_catalog_source(entry.get("catalog_source"))
    return {
        "asset_id": record.get("asset_id"),
        "asset_type": asset_type,
        "relative_file": record.get("relative_file") or "",
        "source": entry.get("source") or "",
        "display_name": entry.get("display_name"),
        "tags_json": json.dumps(tags if isinstance(tags, list) else [], ensure_ascii=False),
        "available": 1 if entry.get("available") else 0,
        "slot": slot,
        "layer": layer,
        "covers_slots_json": json.dumps(covers_slots, ensure_ascii=False),
        "catalog_source": catalog_source,
        "size_bytes": record.get("size_bytes") or 0,
        "sha256": record.get("sha256") or "",
    }


def import_package(conn, package_dir, assets_root, expected_garments: int = 2) -> ImportResult:
    """Validate and publish one package.  Raises on failure without side effects."""
    report = validate_package(package_dir, expected_garments=expected_garments)
    if not report.ok:
        raise PackageInvalidError("\n".join(report.errors))

    manifest = report.manifest
    person_id = manifest["person_id"]
    catalog_version = manifest["catalog_version"]
    pose_id = manifest.get("pose_id")
    digest = _content_digest(report)

    root = Path(assets_root).resolve()
    destination = (root / person_id / catalog_version).resolve()
    if not destination.is_relative_to(root) or destination == root:
        raise PackageInvalidError("目标目录必须位于资产存储目录内")
    staging = None
    created_destination = False
    try:
        conn.execute("BEGIN IMMEDIATE")
        existing = db.get_version(conn, person_id, catalog_version)
        if existing is not None:
            if existing["content_digest"] != digest:
                raise VersionConflictError(f"版本 {catalog_version} 已发布但内容不同；请使用新版本号")
            conn.execute("COMMIT")
            return ImportResult(reused=True, person_id=person_id, catalog_version=catalog_version)
        if destination.exists():
            raise VersionConflictError("目标目录已存在但尚未登记，请检查后使用新版本号")
        root.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix=".import-", dir=root)).resolve()
        for record in report.assets:
            if not record.get("sha256") or not record.get("relative_file"):
                continue
            source = Path(package_dir) / record["relative_file"]
            target = staging / record["relative_file"]
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            if hashlib.sha256(target.read_bytes()).hexdigest() != record["sha256"]:
                raise PackageInvalidError("源资产在校验后发生变化，请重新导入")

        destination.parent.mkdir(parents=True, exist_ok=True)
        _rename_dir_with_retry(staging, destination)
        staging = None
        created_destination = True

        published_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        person_entry = next(
            (a for a in manifest["assets"] if a.get("asset_type") == "person"),
            {},
        )
        person_display_name = (
            str(manifest.get("person_display_name") or person_entry.get("display_name") or person_id).strip()
            or person_id
        )
        body_meas = manifest.get("body_measurements")
        body_meas_json = json.dumps(body_meas if isinstance(body_meas, dict) else {}, ensure_ascii=False)
        conn.execute(
            "INSERT INTO catalog_versions"
            " (person_id, catalog_version, pose_id, content_digest, storage_dir, published_at,"
            "  display_name, body_measurements)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                person_id,
                catalog_version,
                pose_id,
                digest,
                str(destination),
                published_at,
                person_display_name,
                body_meas_json,
            ),
        )
        for record in report.assets:
            if not record.get("sha256"):
                continue
            meta = _asset_meta(manifest, record)
            conn.execute(
                "INSERT INTO assets"
                " (person_id, catalog_version, asset_id, asset_type, relative_file, source,"
                "  display_name, tags, available, slot, layer, covers_slots, catalog_source,"
                "  size_bytes, sha256)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    person_id,
                    catalog_version,
                    meta["asset_id"],
                    meta["asset_type"],
                    meta["relative_file"],
                    meta["source"],
                    meta["display_name"],
                    meta["tags_json"],
                    meta["available"],
                    meta["slot"],
                    meta["layer"],
                    meta["covers_slots_json"],
                    meta["catalog_source"],
                    meta["size_bytes"],
                    meta["sha256"],
                ),
            )
        conn.execute("COMMIT")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        cleanup = destination if created_destination else staging
        if cleanup is not None and cleanup.resolve().is_relative_to(root) and cleanup.resolve() != root:
            shutil.rmtree(cleanup, ignore_errors=True)
        raise

    return ImportResult(
        published=True,
        person_id=person_id,
        catalog_version=catalog_version,
        storage_dir=str(destination),
    )


def validate_single_glb_bytes(glb_bytes: bytes) -> dict:
    """Validate an uploaded raw .glb payload and return geometry metadata."""
    if not glb_bytes or len(glb_bytes) < 20:
        raise PackageInvalidError("上传的 GLB 文件为空或格式不完整")
    if len(glb_bytes) > MAX_UPLOAD_GLB_BYTES:
        raise PackageInvalidError(f"GLB 文件超过上限（最大 {MAX_UPLOAD_GLB_BYTES // (1024 * 1024)} MiB）")
    if glb_bytes[:4] != b"glTF":
        raise PackageInvalidError("上传文件不是有效的二进制 glTF 2.0 (.glb) 格式")

    with tempfile.NamedTemporaryFile(suffix=".glb", delete=False) as tmp:
        tmp.write(glb_bytes)
        tmp_path = Path(tmp.name)
    try:
        _, container_errors, _ = _inspect_glb_container(tmp_path)
        if container_errors:
            raise PackageInvalidError("；".join(container_errors))
        mesh, err = _load_glb(tmp_path)
        if err or mesh is None:
            raise PackageInvalidError(err or "无法解析 GLB 网格")
        geom, geom_errors, _ = _check_geometry(mesh)
        if geom_errors or geom is None:
            raise PackageInvalidError("；".join(geom_errors) if geom_errors else "GLB 网格几何校验失败")
        return geom
    finally:
        tmp_path.unlink(missing_ok=True)


def _rename_dir_with_retry(src: Path, dst: Path, *, attempts: int = 10, delay_s: float = 0.03) -> None:
    """Rename staging dir to destination, retrying transient Windows AV/indexer locks."""
    for idx in range(attempts):
        try:
            src.rename(dst)
            return
        except PermissionError:
            if idx + 1 >= attempts:
                raise
            time.sleep(delay_s)


def _new_user_version() -> str:
    return f"user-{time.strftime('%Y%m%d%H%M%S', time.gmtime())}-{secrets.token_hex(2)}"


def _ensure_safe_id(value: str, field_name: str) -> str:
    cleaned = (value or "").strip()
    if not _SAFE_ID_RE.fullmatch(cleaned):
        raise PackageInvalidError(f"{field_name} 须为 1–64 位字母、数字、下划线或短横线，且以字母或数字开头")
    return cleaned


def _copy_existing_assets(existing_rows, src_dir: str, staging: Path, skip_id: str) -> list[dict]:
    records: list[dict] = []
    for row in existing_rows:
        if row["asset_id"] == skip_id:
            continue
        rel = row["relative_file"]
        src_file = Path(src_dir) / rel
        if not src_file.is_file():
            raise PackageInvalidError(f"旧版本资产文件缺失：{rel}")
        dst_file = staging / rel
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_file, dst_file)
        raw = dst_file.read_bytes()
        records.append(
            {
                "asset_id": row["asset_id"],
                "asset_type": row["asset_type"],
                "relative_file": rel,
                "source": row["source"] or "existing",
                "display_name": row["display_name"],
                "tags": json.loads(row["tags"]),
                "available": bool(row["available"]),
                "slot": row["slot"],
                "layer": int(row["layer"]),
                "covers_slots": json.loads(row["covers_slots"]),
                "catalog_source": (
                    row["catalog_source"] if "catalog_source" in row.keys() else "personal"
                ),
                "size_bytes": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest(),
            }
        )
    return records


def _finalize_version_tx(
    conn,
    staging: Path,
    destination: Path,
    pid: str,
    new_version: str,
    pose_id: str,
    next_records: list[dict],
    display_name: str = "",
    body_measurements_json: str = "{}",
    prev_version: str | None = None,
    deleted_asset_id: str | None = None,
) -> None:
    manifest_assets = []
    for rec in next_records:
        entry = {
            "asset_type": rec["asset_type"],
            "asset_id": rec["asset_id"],
            "relative_file": rec["relative_file"],
            "source": rec["source"],
        }
        if rec.get("display_name") and rec["asset_type"] == "person":
            entry["display_name"] = rec["display_name"]
        if rec["asset_type"] == "garment":
            entry.update(
                {
                    "display_name": rec["display_name"],
                    "tags": rec["tags"],
                    "available": rec["available"],
                    "slot": rec["slot"],
                    "layer": rec["layer"],
                    "covers_slots": rec["covers_slots"],
                    "catalog_source": rec.get("catalog_source", "personal"),
                }
            )
        manifest_assets.append(entry)

    try:
        parsed_meas = json.loads(body_measurements_json or "{}")
        if not isinstance(parsed_meas, dict):
            parsed_meas = {}
    except Exception:
        parsed_meas = {}

    manifest_obj = {
        "schema_version": SUPPORTED_SCHEMA_VERSION,
        "person_id": pid,
        "catalog_version": new_version,
        "pose_id": pose_id,
        "assets": manifest_assets,
    }
    if display_name.strip():
        manifest_obj["person_display_name"] = display_name.strip()
    if parsed_meas:
        manifest_obj["body_measurements"] = parsed_meas
    (staging / "manifest.json").write_text(
        json.dumps(manifest_obj, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    digest_calc = hashlib.sha256()
    digest_calc.update(json.dumps(manifest_obj, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    for rec in sorted(next_records, key=lambda x: x["relative_file"]):
        digest_calc.update(rec["relative_file"].encode("utf-8"))
        digest_calc.update(rec["sha256"].encode("ascii"))
    content_digest = digest_calc.hexdigest()

    destination.parent.mkdir(parents=True, exist_ok=True)
    _rename_dir_with_retry(staging, destination)

    published_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    conn.execute(
        "INSERT INTO catalog_versions"
        " (person_id, catalog_version, pose_id, content_digest, storage_dir, published_at,"
        "  display_name, body_measurements)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            pid,
            new_version,
            pose_id,
            content_digest,
            str(destination),
            published_at,
            display_name.strip() or pid,
            json.dumps(parsed_meas, ensure_ascii=False),
        ),
    )
    for rec in next_records:
        conn.execute(
            "INSERT INTO assets"
            " (person_id, catalog_version, asset_id, asset_type, relative_file, source,"
            "  display_name, tags, available, slot, layer, covers_slots, catalog_source,"
            "  size_bytes, sha256)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                pid,
                new_version,
                rec["asset_id"],
                rec["asset_type"],
                rec["relative_file"],
                rec["source"],
                rec["display_name"],
                json.dumps(rec["tags"], ensure_ascii=False),
                1 if rec["available"] else 0,
                rec["slot"],
                rec["layer"],
                json.dumps(rec["covers_slots"], ensure_ascii=False),
                rec.get("catalog_source", "personal"),
                rec["size_bytes"],
                rec["sha256"],
            ),
        )
    # Keep merchant SKU foreign keys aligned with the new catalog version when
    # merchant garments are carried forward; take deleted SKUs offline cleanly.
    if prev_version:
        conn.execute(
            "UPDATE merchant_products "
            "SET catalog_version = ? "
            "WHERE person_id = ? AND catalog_version = ? "
            "  AND EXISTS ("
            "    SELECT 1 FROM assets a "
            "    WHERE a.person_id = merchant_products.person_id "
            "      AND a.catalog_version = ? "
            "      AND a.asset_id = merchant_products.asset_id "
            "      AND a.catalog_source = 'merchant'"
            "  )",
            (new_version, pid, prev_version, new_version),
        )
        if deleted_asset_id:
            conn.execute(
                "UPDATE merchant_products "
                "SET listing_status = 'offline', updated_at = ? "
                "WHERE person_id = ? AND catalog_version = ? AND asset_id = ?",
                (published_at, pid, prev_version, deleted_asset_id),
            )
    conn.execute("COMMIT")


def publish_uploaded_asset(
    conn,
    assets_root,
    *,
    person_id: str,
    asset_type: str,
    glb_bytes: bytes,
    display_name: str,
    slot: str = "inner_top",
    tags: list[str] | None = None,
    asset_id: str | None = None,
    catalog_source: str = "personal",
) -> dict:
    """Validate and atomically publish a new or updated user/merchant-uploaded GLB asset."""
    pid = _ensure_safe_id(person_id, "person_id")
    if asset_type not in ALLOWED_ASSET_TYPES:
        raise PackageInvalidError(f"不支持的资产类型：{asset_type}")
    clean_name = (display_name or "").strip()
    if not clean_name:
        raise PackageInvalidError("display_name 不能为空")

    if asset_type == "person":
        effective_id = pid
        effective_slot = "body"
        effective_layer = 0
        covers_slots: list[str] = []
        effective_source = "personal"
    else:
        if slot not in ALLOWED_GARMENT_SLOTS:
            raise PackageInvalidError(f"不支持的服装槽位：{slot}")
        try:
            effective_source = db.normalize_catalog_source(catalog_source)
        except ValueError as exc:
            raise PackageInvalidError(str(exc)) from exc
        effective_slot = slot
        effective_layer = 2 if slot == "outerwear" else 1
        covers_slots = ["inner_top"] if slot == "outerwear" else []
        raw_id = asset_id.strip() if asset_id else f"custom-{slot.replace('_', '-')}-{secrets.token_hex(3)}"
        effective_id = _ensure_safe_id(raw_id, "asset_id")
        if effective_id == pid:
            raise PackageInvalidError("成衣 asset_id 不能与 person_id 相同")

    validate_single_glb_bytes(glb_bytes)

    root = Path(assets_root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    new_version = _new_user_version()
    destination = (root / pid / new_version).resolve()
    if not destination.is_relative_to(root) or destination == root:
        raise PackageInvalidError("目标路径越界")

    clean_tags = [str(t).strip() for t in (tags or []) if str(t).strip()]
    staging = Path(tempfile.mkdtemp(prefix=".upload-", dir=root)).resolve()
    created_destination = False
    try:
        conn.execute("BEGIN IMMEDIATE")
        cur_ver = db.get_current_version(conn, pid)
        existing_rows = db.get_assets(conn, pid, cur_ver["catalog_version"]) if cur_ver else []

        if cur_ver is None and asset_type != "person":
            raise PackageInvalidError(f"人物 {pid} 尚未初始化，请先上传人台或导入基础目录")

        pose_id = cur_ver["pose_id"] if cur_ver else "standing-001"
        next_records = (
            _copy_existing_assets(existing_rows, cur_ver["storage_dir"], staging, effective_id)
            if cur_ver is not None
            else []
        )

        new_rel = f"{effective_id}.glb"
        new_file = staging / new_rel
        new_file.parent.mkdir(parents=True, exist_ok=True)
        new_file.write_bytes(glb_bytes)
        new_records_item = {
            "asset_id": effective_id,
            "asset_type": asset_type,
            "relative_file": new_rel,
            "source": "merchant-upload" if effective_source == "merchant" else "user-upload",
            "display_name": clean_name,
            "tags": clean_tags,
            "available": True,
            "slot": effective_slot,
            "layer": effective_layer,
            "covers_slots": covers_slots,
            "catalog_source": effective_source,
            "size_bytes": len(glb_bytes),
            "sha256": hashlib.sha256(glb_bytes).hexdigest(),
        }
        next_records.append(new_records_item)

        prev_display = (
            (cur_ver["display_name"] if cur_ver and "display_name" in cur_ver.keys() else "") or ""
        )
        prev_meas = (
            (cur_ver["body_measurements"] if cur_ver and "body_measurements" in cur_ver.keys() else "{}")
            or "{}"
        )
        eff_display = clean_name if asset_type == "person" else (prev_display or pid)
        _finalize_version_tx(
            conn,
            staging,
            destination,
            pid,
            new_version,
            pose_id,
            next_records,
            display_name=eff_display,
            body_measurements_json=prev_meas,
            prev_version=cur_ver["catalog_version"] if cur_ver else None,
        )
        staging = None
        created_destination = True
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        cleanup = destination if created_destination else staging
        if cleanup is not None and cleanup.resolve().is_relative_to(root) and cleanup.resolve() != root:
            shutil.rmtree(cleanup, ignore_errors=True)
        raise

    return {
        "person_id": pid,
        "catalog_version": new_version,
        "pose_id": pose_id,
        "asset_id": effective_id,
        "asset_type": asset_type,
        "catalog_source": effective_source,
        "asset_url": f"/v1/assets/{pid}/{new_version}/{effective_id}",
    }


def delete_published_garment(
    conn,
    assets_root,
    *,
    person_id: str,
    asset_id: str,
) -> dict:
    """Publish a new catalog version with a single garment removed (cannot remove person or last garment)."""
    pid = _ensure_safe_id(person_id, "person_id")
    aid = _ensure_safe_id(asset_id, "asset_id")
    root = Path(assets_root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    new_version = _new_user_version()
    destination = (root / pid / new_version).resolve()
    if not destination.is_relative_to(root) or destination == root:
        raise PackageInvalidError("目标路径越界")

    staging = Path(tempfile.mkdtemp(prefix=".delete-", dir=root)).resolve()
    created_destination = False
    try:
        conn.execute("BEGIN IMMEDIATE")
        cur_ver = db.get_current_version(conn, pid)
        if cur_ver is None:
            raise LookupError(f"人物不存在：{pid}")
        existing_rows = db.get_assets(conn, pid, cur_ver["catalog_version"])
        target_row = next((r for r in existing_rows if r["asset_id"] == aid), None)
        if target_row is None:
            raise LookupError(f"未找到成衣：{aid}")
        if target_row["asset_type"] != "garment":
            raise PackageInvalidError("不允许删除人台模型，如需更换请上传新人台")

        remaining_garments = [
            r for r in existing_rows if r["asset_type"] == "garment" and r["asset_id"] != aid
        ]
        if not remaining_garments:
            raise PackageInvalidError("至少保留一件成衣，不能删除最后一件")

        pose_id = cur_ver["pose_id"]
        next_records = _copy_existing_assets(existing_rows, cur_ver["storage_dir"], staging, aid)
        prev_display = (
            (cur_ver["display_name"] if "display_name" in cur_ver.keys() else "") or pid
        )
        prev_meas = (
            (cur_ver["body_measurements"] if "body_measurements" in cur_ver.keys() else "{}")
            or "{}"
        )
        _finalize_version_tx(
            conn,
            staging,
            destination,
            pid,
            new_version,
            pose_id,
            next_records,
            display_name=prev_display,
            body_measurements_json=prev_meas,
            prev_version=cur_ver["catalog_version"],
            deleted_asset_id=aid,
        )
        staging = None
        created_destination = True
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        cleanup = destination if created_destination else staging
        if cleanup is not None and cleanup.resolve().is_relative_to(root) and cleanup.resolve() != root:
            shutil.rmtree(cleanup, ignore_errors=True)
        raise

    return {
        "person_id": pid,
        "catalog_version": new_version,
        "deleted_asset_id": aid,
    }


def publish_generated_person_body(
    conn,
    assets_root,
    *,
    person_id: str,
    glb_bytes: bytes,
    display_name: str,
    source: str,
    body_measurements: dict,
) -> dict:
    """Validate and atomically publish a generated person body GLB.

    Preserves any existing garments under the same ``person_id`` while updating
    the body mesh and ``catalog_versions.body_measurements``.
    """
    pid = _ensure_safe_id(person_id, "person_id")
    clean_name = (display_name or "").strip() or pid
    clean_source = (source or "").strip() or "parametric-body-deform-v2"
    validate_single_glb_bytes(glb_bytes)

    root = Path(assets_root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    new_version = _new_user_version()
    destination = (root / pid / new_version).resolve()
    if not destination.is_relative_to(root) or destination == root:
        raise PackageInvalidError("目标路径越界")

    staging = Path(tempfile.mkdtemp(prefix=".genbody-", dir=root)).resolve()
    created_destination = False
    try:
        conn.execute("BEGIN IMMEDIATE")
        cur_ver = db.get_current_version(conn, pid)
        existing_rows = db.get_assets(conn, pid, cur_ver["catalog_version"]) if cur_ver else []
        pose_id = cur_ver["pose_id"] if cur_ver else "standing-001"
        next_records = (
            _copy_existing_assets(existing_rows, cur_ver["storage_dir"], staging, pid)
            if cur_ver is not None
            else []
        )

        new_rel = f"{pid}.glb"
        new_file = staging / new_rel
        new_file.parent.mkdir(parents=True, exist_ok=True)
        new_file.write_bytes(glb_bytes)
        next_records.insert(
            0,
            {
                "asset_id": pid,
                "asset_type": "person",
                "relative_file": new_rel,
                "source": clean_source,
                "display_name": clean_name,
                "tags": [],
                "available": True,
                "slot": "body",
                "layer": 0,
                "covers_slots": [],
                "catalog_source": "personal",
                "size_bytes": len(glb_bytes),
                "sha256": hashlib.sha256(glb_bytes).hexdigest(),
            },
        )
        meas_json = json.dumps(
            body_measurements if isinstance(body_measurements, dict) else {},
            ensure_ascii=False,
        )
        _finalize_version_tx(
            conn,
            staging,
            destination,
            pid,
            new_version,
            pose_id,
            next_records,
            display_name=clean_name,
            body_measurements_json=meas_json,
            prev_version=cur_ver["catalog_version"] if cur_ver else None,
        )
        staging = None
        created_destination = True
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        cleanup = destination if created_destination else staging
        if cleanup is not None and cleanup.resolve().is_relative_to(root) and cleanup.resolve() != root:
            shutil.rmtree(cleanup, ignore_errors=True)
        raise

    return {
        "person_id": pid,
        "catalog_version": new_version,
        "pose_id": pose_id,
        "asset_id": pid,
        "asset_type": "person",
        "source": clean_source,
        "asset_url": f"/v1/assets/{pid}/{new_version}/{pid}",
    }
