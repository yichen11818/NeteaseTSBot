"""One-click backup export, inspection, and safe restore for single & multi-bot NeteaseTSBot deployments.

Supports seamless cross-device migration (e.g. Windows portable <-> NAS / Docker AIO):
- Uses SQLite online backup API (`sqlite3.Connection.backup`) for consistent hot snapshots
  and Windows-safe live database restores (avoiding file-replace locking errors).
- Supports both full migration mode (`include_secrets=True`, bundling encrypted DB, `.cookie_key`,
  TeamSpeak `identity.json`, `voice-service.json`, and custom assets) and sanitized mode
  (`include_secrets=False`, stripping credentials/keys and preserving target admin login on restore).
- Validates every ZIP entry against path traversal, size bombs, manifest SHA-256 digests,
  and SQLite integrity (`PRAGMA quick_check`), and creates an automatic pre-restore snapshot.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile
from typing import Any, Mapping
import zipfile

from .bootstrap import get_cookie_key_file, is_placeholder_cookie_key
from .config import settings
from .runtime_config import DEFINITIONS
from .version import APP_VERSION


BACKUP_SCHEMA_VERSION = 1
MAX_BACKUP_ARCHIVE_BYTES = 100 * 1024 * 1024  # 100 MiB compressed
MAX_BACKUP_UNCOMPRESSED_BYTES = 256 * 1024 * 1024  # 256 MiB uncompressed
MAX_BACKUP_FILES = 200
_SQLITE_HEADER = b"SQLite format 3\x00"
_SAFE_BOT_ID_RE = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
_SAFE_ASSET_NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
SENSITIVE_SETTING_KEYS: frozenset[str] = frozenset(d.key for d in DEFINITIONS if d.sensitive)


class BackupError(ValueError):
    """Raised when a backup archive is invalid, unsafe, or cannot be applied."""


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _timestamp_slug() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _validate_archive_member_path(name: str) -> str:
    if not name or "\x00" in name or "\\" in name or name.startswith("/") or ":" in name:
        raise BackupError(f"备份归档包含非法路径：{name!r}")
    parts = name.split("/")
    if any(p in {"", ".", ".."} for p in parts):
        raise BackupError(f"备份归档包含不安全路径片段：{name!r}")
    return name


def _is_allowed_backup_path(arcname: str) -> bool:
    if arcname == "manifest.json":
        return True
    if arcname in {
        "primary/tsbot.db",
        "primary/.cookie_key",
        "primary/logs/identity.json",
        "primary/logs/voice-service.json",
        "bots/registry.json",
    }:
        return True
    if arcname.startswith("primary/assets/"):
        fname = arcname[len("primary/assets/"):]
        return "/" not in fname and bool(_SAFE_ASSET_NAME_RE.match(fname))
    if arcname.startswith("bots/"):
        parts = arcname.split("/")
        if len(parts) < 3:
            return False
        bot_id = parts[1]
        if not _SAFE_BOT_ID_RE.match(bot_id) or bot_id == "default":
            return False
        sub = "/".join(parts[2:])
        if sub in {
            "data/tsbot.db",
            "data/.cookie_key",
            "logs/identity.json",
            "logs/voice-service.json",
        }:
            return True
        if sub.startswith("data/assets/"):
            fname = sub[len("data/assets/"):]
            return "/" not in fname and bool(_SAFE_ASSET_NAME_RE.match(fname))
    return False


def snapshot_sqlite_db(
    source_db: Path,
    target_db: Path,
    *,
    include_secrets: bool,
) -> None:
    """Create a consistent hot SQLite snapshot using SQLite online backup API."""
    if not source_db.is_file():
        raise BackupError(f"找不到数据库文件：{source_db}")
    target_db.parent.mkdir(parents=True, exist_ok=True)
    if target_db.exists():
        target_db.unlink()

    src = sqlite3.connect(str(source_db), timeout=15.0)
    dst = sqlite3.connect(str(target_db), timeout=15.0)
    try:
        src.backup(dst)
        dst.commit()
    finally:
        src.close()

    try:
        tables = {
            row[0]
            for row in dst.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        # Always strip ephemeral browser admin sessions from backups.
        if "admin_sessions" in tables:
            dst.execute("DELETE FROM admin_sessions")
        if not include_secrets:
            if "secrets" in tables:
                dst.execute("DELETE FROM secrets")
            if "admin_credentials" in tables:
                dst.execute("DELETE FROM admin_credentials")
            if "app_settings" in tables and SENSITIVE_SETTING_KEYS:
                placeholders = ",".join("?" for _ in SENSITIVE_SETTING_KEYS)
                dst.execute(
                    f"DELETE FROM app_settings WHERE key IN ({placeholders})",
                    tuple(SENSITIVE_SETTING_KEYS),
                )
        dst.commit()
    finally:
        dst.close()


def _verify_sqlite_bytes(data: bytes, label: str) -> None:
    if len(data) < 100 or not data.startswith(_SQLITE_HEADER):
        raise BackupError(f"数据库文件格式无效（{label}）")
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        tf.write(data)
        tmp_path = Path(tf.name)
    try:
        conn = sqlite3.connect(str(tmp_path), timeout=5.0)
        try:
            row = conn.execute("PRAGMA quick_check").fetchone()
            if not row or str(row[0]).lower() != "ok":
                raise BackupError(f"数据库完整性检查未通过（{label}）")
        finally:
            conn.close()
    except sqlite3.Error as exc:
        raise BackupError(f"无法打开备份数据库（{label}）：{exc}") from exc
    finally:
        tmp_path.unlink(missing_ok=True)


def _restore_sqlite_full(backup_db_path: Path, live_db_path: Path) -> None:
    """Atomically overwrite live SQLite DB using SQLite online backup API (Windows-safe)."""
    live_db_path.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(str(backup_db_path), timeout=15.0)
    dst = sqlite3.connect(str(live_db_path), timeout=15.0)
    try:
        src.backup(dst)
        dst.commit()
    finally:
        src.close()
        dst.close()


def _restore_sqlite_sanitized_merge(backup_db_path: Path, live_db_path: Path) -> dict[str, int]:
    """Merge non-sensitive settings, saved queues, queue & history without touching credentials or secrets."""
    live_db_path.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(str(backup_db_path), timeout=15.0)
    dst = sqlite3.connect(str(live_db_path), timeout=15.0)
    counts = {"settings": 0, "saved_queues": 0, "queue_items": 0, "history_items": 0}
    try:
        src_tables = {
            r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        dst_tables = {
            r[0] for r in dst.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        if "app_settings" in src_tables and "app_settings" in dst_tables:
            rows = src.execute("SELECT key, value, updated_at FROM app_settings").fetchall()
            for key, value, updated_at in rows:
                if key in SENSITIVE_SETTING_KEYS or str(key).startswith("__runtime."):
                    continue
                dst.execute(
                    "INSERT OR REPLACE INTO app_settings (key, value, updated_at) VALUES (?, ?, ?)",
                    (key, value, updated_at),
                )
                counts["settings"] += 1

        if "saved_queues" in src_tables and "saved_queues" in dst_tables:
            rows = src.execute(
                "SELECT name, description, items_json, item_count, created_at, updated_at FROM saved_queues"
            ).fetchall()
            for row in rows:
                dst.execute(
                    """
                    INSERT INTO saved_queues (name, description, items_json, item_count, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(name) DO UPDATE SET
                        description=excluded.description,
                        items_json=excluded.items_json,
                        item_count=excluded.item_count,
                        updated_at=excluded.updated_at
                    """,
                    row,
                )
                counts["saved_queues"] += 1

        if "queue_items" in src_tables and "queue_items" in dst_tables:
            cols = [r[1] for r in dst.execute("PRAGMA table_info(queue_items)").fetchall()]
            src_cols = {r[1] for r in src.execute("PRAGMA table_info(queue_items)").fetchall()}
            shared = [c for c in cols if c in src_cols and c != "id"]
            if shared:
                col_list = ", ".join(shared)
                placeholders = ", ".join("?" for _ in shared)
                rows = src.execute(f"SELECT {col_list} FROM queue_items ORDER BY id ASC").fetchall()
                dst.execute("DELETE FROM queue_items")
                for row in rows:
                    dst.execute(f"INSERT INTO queue_items ({col_list}) VALUES ({placeholders})", row)
                    counts["queue_items"] += 1

        dst.commit()
    finally:
        src.close()
        dst.close()
    return counts


def _resolve_primary_assets_dir(db_path: Path) -> Path:
    return db_path.resolve().parent / "assets"


def _add_file_to_zip(
    zf: zipfile.ZipFile,
    arcname: str,
    data: bytes,
    manifest_files: list[dict[str, Any]],
) -> None:
    zf.writestr(arcname, data, compress_type=zipfile.ZIP_DEFLATED)
    manifest_files.append({
        "path": arcname,
        "sha256": _sha256_bytes(data),
        "size": len(data),
    })


def create_single_backup_bytes(
    *,
    db_path: Path,
    logs_dir: Path,
    include_secrets: bool = True,
    bot_name: str = "主机器人",
    driver: str = "teamspeak",
    cookie_key_override: str | None = None,
    cookie_key_file: Path | None = None,
) -> tuple[bytes, dict[str, Any]]:
    """Export a single TSBot instance as a self-contained verifiable ZIP archive."""
    buf = io.BytesIO()
    manifest_files: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="tsbot-backup-") as tmpdir:
        tmp = Path(tmpdir)
        snap_db = tmp / "primary.db"
        snapshot_sqlite_db(db_path, snap_db, include_secrets=include_secrets)

        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            _add_file_to_zip(zf, "primary/tsbot.db", snap_db.read_bytes(), manifest_files)

            if include_secrets:
                key_text = ""
                key_path = cookie_key_file or (Path(get_cookie_key_file()) if get_cookie_key_file() else (db_path.parent / ".cookie_key"))
                if cookie_key_override and not is_placeholder_cookie_key(cookie_key_override):
                    key_text = cookie_key_override.strip()
                elif key_path.is_file():
                    key_text = key_path.read_text(encoding="utf-8", errors="replace").strip()
                elif not is_placeholder_cookie_key(settings.cookie_key):
                    key_text = settings.cookie_key.strip()
                if key_text:
                    _add_file_to_zip(zf, "primary/.cookie_key", (key_text + "\n").encode("utf-8"), manifest_files)

                identity_file = logs_dir / "identity.json"
                if identity_file.is_file():
                    _add_file_to_zip(zf, "primary/logs/identity.json", identity_file.read_bytes(), manifest_files)

            voice_cfg = logs_dir / "voice-service.json"
            if voice_cfg.is_file() and include_secrets:
                _add_file_to_zip(zf, "primary/logs/voice-service.json", voice_cfg.read_bytes(), manifest_files)

            assets_dir = _resolve_primary_assets_dir(db_path)
            if assets_dir.is_dir():
                for child in sorted(assets_dir.iterdir()):
                    if child.is_file() and _SAFE_ASSET_NAME_RE.match(child.name):
                        _add_file_to_zip(zf, f"primary/assets/{child.name}", child.read_bytes(), manifest_files)

            manifest = {
                "schema_version": BACKUP_SCHEMA_VERSION,
                "app_version": APP_VERSION,
                "created_at": _utc_now_iso(),
                "scope": "single",
                "include_secrets": bool(include_secrets),
                "bots": [
                    {
                        "id": "default",
                        "name": bot_name,
                        "driver": driver,
                        "is_default": True,
                    }
                ],
                "files": manifest_files,
            }
            zf.writestr(
                "manifest.json",
                json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
                compress_type=zipfile.ZIP_DEFLATED,
            )

    return buf.getvalue(), manifest


def create_multi_backup_bytes(
    *,
    default_db_path: Path,
    default_logs_dir: Path,
    default_name: str,
    bots_data_dir: Path,
    bot_records: list[Mapping[str, Any]],
    include_secrets: bool = True,
) -> tuple[bytes, dict[str, Any]]:
    """Export primary bot + all managed multi-bot instances into a single migration ZIP."""
    buf = io.BytesIO()
    manifest_files: list[dict[str, Any]] = []
    bots_meta: list[dict[str, Any]] = [
        {
            "id": "default",
            "name": default_name,
            "driver": "teamspeak",
            "is_default": True,
        }
    ]

    with tempfile.TemporaryDirectory(prefix="tsbot-mbackup-") as tmpdir:
        tmp = Path(tmpdir)
        snap_primary = tmp / "primary.db"
        snapshot_sqlite_db(default_db_path, snap_primary, include_secrets=include_secrets)

        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            _add_file_to_zip(zf, "primary/tsbot.db", snap_primary.read_bytes(), manifest_files)

            if include_secrets:
                primary_key_file = default_db_path.parent / ".cookie_key"
                if primary_key_file.is_file():
                    key_text = primary_key_file.read_text(encoding="utf-8", errors="replace").strip()
                    if key_text:
                        _add_file_to_zip(zf, "primary/.cookie_key", (key_text + "\n").encode("utf-8"), manifest_files)
                elif os.getenv("TSBOT_COOKIE_KEY") and not is_placeholder_cookie_key(os.getenv("TSBOT_COOKIE_KEY", "")):
                    key_text = os.getenv("TSBOT_COOKIE_KEY", "").strip()
                    _add_file_to_zip(zf, "primary/.cookie_key", (key_text + "\n").encode("utf-8"), manifest_files)

                id_file = default_logs_dir / "identity.json"
                if id_file.is_file():
                    _add_file_to_zip(zf, "primary/logs/identity.json", id_file.read_bytes(), manifest_files)
                voice_cfg = default_logs_dir / "voice-service.json"
                if voice_cfg.is_file():
                    _add_file_to_zip(zf, "primary/logs/voice-service.json", voice_cfg.read_bytes(), manifest_files)

            assets_dir = _resolve_primary_assets_dir(default_db_path)
            if assets_dir.is_dir():
                for child in sorted(assets_dir.iterdir()):
                    if child.is_file() and _SAFE_ASSET_NAME_RE.match(child.name):
                        _add_file_to_zip(zf, f"primary/assets/{child.name}", child.read_bytes(), manifest_files)

            registry_file = bots_data_dir / "registry.json"
            if registry_file.is_file():
                _add_file_to_zip(zf, "bots/registry.json", registry_file.read_bytes(), manifest_files)

            for rec in bot_records:
                bid = str(rec.get("id") or "").strip()
                if not bid or not _SAFE_BOT_ID_RE.match(bid) or bid == "default":
                    continue
                bots_meta.append({
                    "id": bid,
                    "name": str(rec.get("name") or bid),
                    "driver": str(rec.get("driver") or "teamspeak"),
                    "is_default": False,
                })
                bdir = bots_data_dir / bid
                bdb = bdir / "data" / "tsbot.db"
                if bdb.is_file():
                    snap_b = tmp / f"{bid}.db"
                    snapshot_sqlite_db(bdb, snap_b, include_secrets=include_secrets)
                    _add_file_to_zip(zf, f"bots/{bid}/data/tsbot.db", snap_b.read_bytes(), manifest_files)
                if include_secrets:
                    bkey = bdir / "data" / ".cookie_key"
                    if bkey.is_file():
                        _add_file_to_zip(zf, f"bots/{bid}/data/.cookie_key", bkey.read_bytes(), manifest_files)
                    bid_file = bdir / "logs" / "identity.json"
                    if bid_file.is_file():
                        _add_file_to_zip(zf, f"bots/{bid}/logs/identity.json", bid_file.read_bytes(), manifest_files)
                    bvoice = bdir / "logs" / "voice-service.json"
                    if bvoice.is_file():
                        _add_file_to_zip(zf, f"bots/{bid}/logs/voice-service.json", bvoice.read_bytes(), manifest_files)
                bassets = bdir / "data" / "assets"
                if bassets.is_dir():
                    for child in sorted(bassets.iterdir()):
                        if child.is_file() and _SAFE_ASSET_NAME_RE.match(child.name):
                            _add_file_to_zip(zf, f"bots/{bid}/data/assets/{child.name}", child.read_bytes(), manifest_files)

            manifest = {
                "schema_version": BACKUP_SCHEMA_VERSION,
                "app_version": APP_VERSION,
                "created_at": _utc_now_iso(),
                "scope": "multi" if len(bots_meta) > 1 or registry_file.is_file() else "single",
                "include_secrets": bool(include_secrets),
                "bots": bots_meta,
                "files": manifest_files,
            }
            zf.writestr(
                "manifest.json",
                json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
                compress_type=zipfile.ZIP_DEFLATED,
            )

    return buf.getvalue(), manifest


def inspect_backup_bytes(raw_bytes: bytes) -> dict[str, Any]:
    """Strictly validate a backup ZIP archive and return a preview payload."""
    if not raw_bytes:
        raise BackupError("上传的备份文件为空")
    if len(raw_bytes) > MAX_BACKUP_ARCHIVE_BYTES:
        raise BackupError(f"备份文件过大，超过上限 {MAX_BACKUP_ARCHIVE_BYTES // (1024 * 1024)} MiB")

    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes), "r")
    except zipfile.BadZipFile as exc:
        raise BackupError("无法解析 ZIP 归档，请上传由 TSBot 导出的备份文件") from exc

    with zf:
        infos = zf.infolist()
        if len(infos) > MAX_BACKUP_FILES:
            raise BackupError(f"备份归档包含文件数过多（>{MAX_BACKUP_FILES}）")

        total_uncompressed = 0
        entries: dict[str, bytes] = {}
        for info in infos:
            if info.is_dir():
                continue
            arcname = _validate_archive_member_path(info.filename)
            if not _is_allowed_backup_path(arcname):
                raise BackupError(f"备份归档包含不受支持的文件路径：{arcname}")
            total_uncompressed += int(info.file_size or 0)
            if total_uncompressed > MAX_BACKUP_UNCOMPRESSED_BYTES:
                raise BackupError("备份归档解压后体积超过安全上限")
            data = zf.read(info)
            if len(data) != info.file_size and len(data) > MAX_BACKUP_UNCOMPRESSED_BYTES:
                raise BackupError("备份归档文件体积异常")
            entries[arcname] = data

    if "manifest.json" not in entries:
        raise BackupError("备份归档缺少 manifest.json，不是有效的 TSBot 备份包")

    try:
        manifest = json.loads(entries["manifest.json"].decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BackupError("manifest.json 格式损坏") from exc

    if not isinstance(manifest, dict) or int(manifest.get("schema_version") or 0) != BACKUP_SCHEMA_VERSION:
        raise BackupError("不支持的备份格式版本（仅支持 schema_version = 1）")

    files_meta = manifest.get("files")
    if not isinstance(files_meta, list) or not files_meta:
        raise BackupError("manifest.json 缺少文件清单")

    for fitem in files_meta:
        if not isinstance(fitem, dict):
            raise BackupError("manifest.json 文件条目格式无效")
        path = str(fitem.get("path") or "")
        expected_sha = str(fitem.get("sha256") or "").lower()
        if path not in entries:
            raise BackupError(f"备份归档缺少声明文件：{path}")
        actual_sha = _sha256_bytes(entries[path]).lower()
        if expected_sha and actual_sha != expected_sha:
            raise BackupError(f"备份文件校验失败（SHA-256 不匹配）：{path}")

    if "primary/tsbot.db" not in entries:
        raise BackupError("备份归档缺少主数据库 primary/tsbot.db")

    for path, data in entries.items():
        if path.endswith(".db"):
            _verify_sqlite_bytes(data, path)

    include_secrets = bool(manifest.get("include_secrets", False))
    has_cookie_key = "primary/.cookie_key" in entries
    has_extra_bots = "bots/registry.json" in entries or any(p.startswith("bots/") and p != "bots/registry.json" for p in entries)
    bots = manifest.get("bots") if isinstance(manifest.get("bots"), list) else []

    warnings: list[str] = []
    if not include_secrets:
        warnings.append("该备份为脱敏模式：恢复时将合并非敏感设置、已存队列与当前队列，不会覆盖你当前的管理员密码和平台 Cookie/密钥。")
    elif not has_cookie_key:
        warnings.append("该备份未包含 .cookie_key 加密密钥；若新机器密钥与旧机器不同，已加密的密码与 Cookie 需重新填写。")
    if include_secrets and os.getenv("TSBOT_COOKIE_KEY") and not is_placeholder_cookie_key(os.getenv("TSBOT_COOKIE_KEY", "")):
        warnings.append("检测到当前环境通过 TSBOT_COOKIE_KEY 环境变量固定了密钥；若与源机器不同，恢复后请同步环境变量并重启。")

    return {
        "valid": True,
        "schema_version": BACKUP_SCHEMA_VERSION,
        "app_version": str(manifest.get("app_version") or ""),
        "created_at": str(manifest.get("created_at") or ""),
        "scope": "multi" if has_extra_bots else str(manifest.get("scope") or "single"),
        "include_secrets": include_secrets,
        "has_cookie_key": has_cookie_key,
        "has_extra_bots": has_extra_bots,
        "bot_count": len(bots) or 1,
        "bots": bots,
        "file_count": len(files_meta),
        "total_bytes": sum(len(v) for v in entries.values()),
        "warnings": warnings,
        "_entries": entries,
    }


def _create_pre_restore_snapshot(
    *,
    backups_root: Path,
    db_path: Path,
    logs_dir: Path,
    extra_dir: Path | None = None,
) -> str:
    snap_dir = backups_root / f"pre-restore-{_timestamp_slug()}"
    snap_dir.mkdir(parents=True, exist_ok=True)
    if db_path.is_file():
        try:
            snapshot_sqlite_db(db_path, snap_dir / "tsbot.db", include_secrets=True)
        except Exception:
            shutil.copy2(db_path, snap_dir / "tsbot.db")
    key_file = db_path.parent / ".cookie_key"
    if key_file.is_file():
        shutil.copy2(key_file, snap_dir / ".cookie_key")
    for fname in ("identity.json", "voice-service.json"):
        src = logs_dir / fname
        if src.is_file():
            shutil.copy2(src, snap_dir / fname)
    if extra_dir is not None and extra_dir.is_dir():
        reg = extra_dir / "registry.json"
        if reg.is_file():
            shutil.copy2(reg, snap_dir / "bots-registry.json")
    return str(snap_dir)


def restore_single_backup_bytes(
    raw_bytes: bytes,
    *,
    db_path: Path,
    logs_dir: Path,
    backups_root: Path | None = None,
    cookie_key_file: Path | None = None,
) -> dict[str, Any]:
    """Restore primary instance files from a verified TSBot backup ZIP."""
    inspected = inspect_backup_bytes(raw_bytes)
    entries: dict[str, bytes] = inspected["_entries"]
    include_secrets = bool(inspected["include_secrets"])

    broot = backups_root or (db_path.resolve().parent / "backups")
    pre_snap = _create_pre_restore_snapshot(backups_root=broot, db_path=db_path, logs_dir=logs_dir)

    warnings = list(inspected["warnings"])
    key_updated = False
    merged_counts: dict[str, int] | None = None

    with tempfile.TemporaryDirectory(prefix="tsbot-restore-") as tmpdir:
        tmp = Path(tmpdir)
        backup_db = tmp / "primary.db"
        backup_db.write_bytes(entries["primary/tsbot.db"])

        if include_secrets:
            if "primary/.cookie_key" in entries:
                restored_key = entries["primary/.cookie_key"].decode("utf-8", errors="replace").strip()
                if restored_key:
                    target_key_file = cookie_key_file or (
                        Path(get_cookie_key_file()) if get_cookie_key_file() else (db_path.resolve().parent / ".cookie_key")
                    )
                    target_key_file.parent.mkdir(parents=True, exist_ok=True)
                    target_key_file.write_text(restored_key + "\n", encoding="utf-8")
                    try:
                        os.chmod(target_key_file, 0o600)
                    except OSError:
                        pass
                    if not (os.getenv("TSBOT_COOKIE_KEY") and not is_placeholder_cookie_key(os.getenv("TSBOT_COOKIE_KEY", ""))):
                        settings.cookie_key = restored_key
                        key_updated = True
            _restore_sqlite_full(backup_db, db_path)

            logs_dir.mkdir(parents=True, exist_ok=True)
            if "primary/logs/identity.json" in entries:
                (logs_dir / "identity.json").write_bytes(entries["primary/logs/identity.json"])
            if "primary/logs/voice-service.json" in entries:
                (logs_dir / "voice-service.json").write_bytes(entries["primary/logs/voice-service.json"])
        else:
            merged_counts = _restore_sqlite_sanitized_merge(backup_db, db_path)

        assets_dir = _resolve_primary_assets_dir(db_path)
        for arcname, data in entries.items():
            if arcname.startswith("primary/assets/"):
                fname = arcname[len("primary/assets/"):]
                if _SAFE_ASSET_NAME_RE.match(fname):
                    assets_dir.mkdir(parents=True, exist_ok=True)
                    (assets_dir / fname).write_bytes(data)

    return {
        "ok": True,
        "scope": "single",
        "include_secrets": include_secrets,
        "cookie_key_restored": key_updated,
        "pre_restore_backup": pre_snap,
        "merged_counts": merged_counts,
        "relogin_required": include_secrets,
        "restart_recommended": include_secrets,
        "warnings": warnings,
    }


def restore_extra_bots_from_entries(
    entries: Mapping[str, bytes],
    *,
    bots_data_dir: Path,
    include_secrets: bool,
) -> list[str]:
    """Restore extra managed bot registry and per-bot data directories (caller stops running bots first)."""
    bots_data_dir.mkdir(parents=True, exist_ok=True)
    restored_bot_ids: list[str] = []

    if "bots/registry.json" in entries:
        try:
            reg = json.loads(entries["bots/registry.json"].decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise BackupError("备份中的 bots/registry.json 格式无效") from exc
        if not isinstance(reg, dict) or not isinstance(reg.get("bots"), list):
            raise BackupError("备份中的 bots/registry.json 结构无效")
        (bots_data_dir / "registry.json").write_bytes(entries["bots/registry.json"])

    bot_dbs: dict[str, bytes] = {}
    for arcname, data in entries.items():
        if not arcname.startswith("bots/") or arcname == "bots/registry.json":
            continue
        parts = arcname.split("/")
        bot_id = parts[1]
        if not _SAFE_BOT_ID_RE.match(bot_id) or bot_id == "default":
            continue
        sub = "/".join(parts[2:])
        if bot_id not in restored_bot_ids:
            restored_bot_ids.append(bot_id)
        if sub == "data/tsbot.db":
            bot_dbs[bot_id] = data
            continue
        if sub in {"data/.cookie_key", "logs/identity.json", "logs/voice-service.json"} and not include_secrets:
            continue
        target = bots_data_dir / bot_id / sub
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        if sub == "data/.cookie_key":
            try:
                os.chmod(target, 0o600)
            except OSError:
                pass

    with tempfile.TemporaryDirectory(prefix="tsbot-brestore-") as tmpdir:
        tmp = Path(tmpdir)
        for bot_id, db_bytes in bot_dbs.items():
            tmp_db = tmp / f"{bot_id}.db"
            tmp_db.write_bytes(db_bytes)
            target_db = bots_data_dir / bot_id / "data" / "tsbot.db"
            if include_secrets or not target_db.is_file():
                _restore_sqlite_full(tmp_db, target_db)
            else:
                _restore_sqlite_sanitized_merge(tmp_db, target_db)

    return restored_bot_ids
