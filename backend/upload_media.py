from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import threading
from typing import Any

from .db import get_sqlite_db_path

REPO_ROOT = Path(__file__).resolve().parent.parent

UPLOAD_AUDIO_EXTENSIONS: frozenset[str] = frozenset({
    ".mp3", ".flac", ".wav", ".m4a", ".aac", ".ogg", ".opus",
    ".webm", ".wma", ".alac", ".aiff", ".ape", ".mka",
})

UPLOAD_VIDEO_EXTENSIONS: frozenset[str] = frozenset({
    ".mp4", ".mov", ".avi", ".mkv", ".flv", ".wmv", ".m4v",
    ".mpg", ".mpeg", ".3gp", ".ts", ".m2ts", ".ogv",
})

UPLOAD_ALL_EXTENSIONS: frozenset[str] = UPLOAD_AUDIO_EXTENSIONS | UPLOAD_VIDEO_EXTENSIONS

_DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
_AUDIO_STREAM_RE = re.compile(r"Stream #\d+:\d+[^\n]*:\s*Audio:\s*([A-Za-z0-9_]+)")
_INPUT_HEADER_RE = re.compile(r"^Input #\d+,", re.MULTILINE)
_UNSAFE_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


class UploadMediaError(ValueError):
    def __init__(self, message: str, *, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class MediaProbe:
    duration_ms: int | None
    has_audio: bool
    audio_codec: str | None
    recognized: bool
    probed: bool


def default_upload_media_dir() -> Path:
    db_path = get_sqlite_db_path()
    if db_path:
        resolved = Path(db_path)
        if not resolved.is_absolute():
            resolved = REPO_ROOT / resolved
        return resolved.parent / "uploads" / "temp_media"
    return REPO_ROOT / "data" / "uploads" / "temp_media"


def safe_upload_filename(raw_name: str) -> str:
    base = Path(str(raw_name or "audio")).name
    cleaned = _UNSAFE_CHARS_RE.sub("_", base)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned or cleaned in {".", ".."}:
        return "audio"
    ext = Path(cleaned).suffix
    stem = cleaned[: len(cleaned) - len(ext)] if ext else cleaned
    max_stem = max(1, 160 - len(ext))
    safe_stem = stem[:max_stem].strip() or "audio"
    return f"{safe_stem}{ext}"


def title_from_upload_filename(raw_name: str) -> str:
    safe = safe_upload_filename(raw_name)
    stem = Path(safe).stem.strip()
    return stem or "本地上传音频"


def is_supported_upload_extension(ext: str) -> bool:
    return ext.lower() in UPLOAD_ALL_EXTENSIONS


def is_video_upload_extension(ext: str) -> bool:
    return ext.lower() in UPLOAD_VIDEO_EXTENSIONS


def extracted_audio_extension(codec: str | None) -> str:
    # Keep AAC in .m4a so encoder priming edit-list metadata stays intact.
    return ".m4a" if (codec or "").lower() == "aac" else ".mka"


def make_upload_track_id(upload_id: str) -> str:
    return f"upload:{upload_id}"


def extract_upload_id(track_id: str) -> str | None:
    raw = str(track_id or "").strip()
    if raw.startswith("upload:"):
        uid = raw[len("upload:"):].strip()
        return uid or None
    return None


def parse_ffmpeg_probe(stderr: str) -> MediaProbe:
    duration_ms: int | None = None
    dur_match = _DURATION_RE.search(stderr or "")
    if dur_match:
        total_s = int(dur_match.group(1)) * 3600 + int(dur_match.group(2)) * 60 + float(dur_match.group(3))
        if total_s > 0:
            duration_ms = int(round(total_s * 1000))
    audio_match = _AUDIO_STREAM_RE.search(stderr or "")
    has_audio = audio_match is not None
    audio_codec = audio_match.group(1).lower() if audio_match else None
    recognized = bool(_INPUT_HEADER_RE.search(stderr or ""))
    return MediaProbe(
        duration_ms=duration_ms,
        has_audio=has_audio,
        audio_codec=audio_codec,
        recognized=recognized,
        probed=True,
    )


def probe_media_file(path: Path, *, timeout_s: float = 20.0) -> MediaProbe:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return MediaProbe(duration_ms=None, has_audio=True, audio_codec=None, recognized=False, probed=False)
    try:
        proc = subprocess.run(
            [ffmpeg_bin, "-hide_banner", "-i", str(path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
            check=False,
        )
        return parse_ffmpeg_probe(proc.stderr or "")
    except (OSError, subprocess.TimeoutExpired):
        return MediaProbe(duration_ms=None, has_audio=True, audio_codec=None, recognized=False, probed=False)


def extract_audio_track(source: Path, target: Path, *, timeout_s: float = 120.0) -> bool:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return False
    try:
        proc = subprocess.run(
            [
                ffmpeg_bin,
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(source),
                "-vn",
                "-sn",
                "-dn",
                "-map",
                "0:a:0",
                "-c:a",
                "copy",
                str(target),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=timeout_s,
            check=False,
        )
        if proc.returncode != 0:
            return False
        return target.is_file() and target.stat().st_size > 0
    except (OSError, subprocess.TimeoutExpired):
        return False


class UploadMediaManager:
    def __init__(
        self,
        root_dir: Path | None = None,
        *,
        max_files: int = 100,
        max_total_bytes: int = 2 * 1024 * 1024 * 1024,
    ) -> None:
        self._root_override = root_dir
        self.max_files = max(1, int(max_files))
        self.max_total_bytes = max(10 * 1024 * 1024, int(max_total_bytes))
        self._records: dict[str, dict[str, Any]] = {}
        self._loaded_dir: Path | None = None
        self._lock = threading.RLock()

    @property
    def root_dir(self) -> Path:
        return self._root_override if self._root_override is not None else default_upload_media_dir()

    @property
    def index_path(self) -> Path:
        return self.root_dir / "index.json"

    def _ensure_loaded(self) -> None:
        with self._lock:
            current = self.root_dir
            if self._loaded_dir == current:
                return
            self._loaded_dir = current
            self._records = {}
            try:
                raw = json.loads(self.index_path.read_text(encoding="utf-8"))
            except (FileNotFoundError, OSError, json.JSONDecodeError):
                return
            if not isinstance(raw, list):
                return
            for item in raw:
                if not isinstance(item, dict):
                    continue
                uid = str(item.get("upload_id") or "").strip()
                fpath = str(item.get("file_path") or "").strip()
                if uid and fpath and Path(fpath).is_file():
                    self._records[uid] = item

    def _save_index(self) -> None:
        with self._lock:
            tmp: Path | None = None
            try:
                self.root_dir.mkdir(parents=True, exist_ok=True)
                tmp = self.root_dir / f"index.{secrets.token_hex(4)}.tmp"
                tmp.write_text(
                    json.dumps(list(self._records.values()), ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                os.replace(str(tmp), str(self.index_path))
            except OSError:
                if tmp is not None:
                    tmp.unlink(missing_ok=True)

    def list_items(self) -> list[dict[str, Any]]:
        with self._lock:
            self._ensure_loaded()
            out = [
                {
                    "upload_id": r["upload_id"],
                    "track_id": r["track_id"],
                    "title": r["title"],
                    "original_name": r["original_name"],
                    "size": r["size"],
                    "duration_ms": r.get("duration_ms"),
                    "extracted_from_video": bool(r.get("extracted_from_video")),
                    "uploaded_at": r.get("uploaded_at"),
                }
                for r in self._records.values()
                if Path(r["file_path"]).is_file()
            ]
        out.sort(key=lambda item: str(item.get("uploaded_at") or ""), reverse=True)
        return out

    def get_record(self, upload_id: str) -> dict[str, Any] | None:
        with self._lock:
            self._ensure_loaded()
            rec = self._records.get(upload_id)
            if rec and Path(rec["file_path"]).is_file():
                return dict(rec)
            return None

    def save_file(
        self,
        *,
        filename: str,
        temp_path: Path,
        max_bytes: int,
        title: str = "",
        active_track_ids: set[str] | None = None,
    ) -> dict[str, Any]:
        safe_name = safe_upload_filename(filename)
        ext = Path(safe_name).suffix.lower()
        if not is_supported_upload_extension(ext):
            temp_path.unlink(missing_ok=True)
            raise UploadMediaError(f"不支持的文件格式「{ext or '未知'}」，仅支持常见音频和视频格式")

        size = temp_path.stat().st_size if temp_path.is_file() else 0
        if size <= 0:
            temp_path.unlink(missing_ok=True)
            raise UploadMediaError("上传的文件为空")
        if size > max_bytes:
            temp_path.unlink(missing_ok=True)
            limit_mb = max(1, int(round(max_bytes / (1024 * 1024))))
            raise UploadMediaError(f"文件超出大小限制（上限 {limit_mb} MiB）", status_code=413)

        self.root_dir.mkdir(parents=True, exist_ok=True)
        upload_id = secrets.token_hex(8)
        dest_path = self.root_dir / f"{upload_id}{ext}"
        shutil.move(str(temp_path), str(dest_path))

        probe = probe_media_file(dest_path)
        if probe.probed and (not probe.recognized or not probe.has_audio):
            dest_path.unlink(missing_ok=True)
            if not probe.recognized:
                raise UploadMediaError("无法识别该音视频文件，请确认文件未损坏且为有效媒体格式")
            raise UploadMediaError("该媒体文件不包含音频轨道，无法播放")

        extracted_from_video = False
        final_path = dest_path
        if is_video_upload_extension(ext) and probe.probed and probe.has_audio:
            target_ext = extracted_audio_extension(probe.audio_codec)
            extracted_path = self.root_dir / f"{upload_id}_audio{target_ext}"
            if extract_audio_track(dest_path, extracted_path):
                dest_path.unlink(missing_ok=True)
                final_path = extracted_path
                extracted_from_video = True
            else:
                extracted_path.unlink(missing_ok=True)

        try:
            os.chmod(final_path, 0o644)
        except OSError:
            pass

        final_size = final_path.stat().st_size
        resolved_title = (title or "").strip()[:255] or title_from_upload_filename(safe_name)
        record = {
            "upload_id": upload_id,
            "track_id": make_upload_track_id(upload_id),
            "title": resolved_title,
            "artist": "本地上传",
            "album": "临时上传",
            "original_name": safe_name,
            "file_path": str(final_path),
            "size": final_size,
            "duration_ms": probe.duration_ms,
            "extracted_from_video": extracted_from_video,
            "played": False,
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
        }
        with self._lock:
            self._ensure_loaded()
            self._records[upload_id] = record
            self._evict_overflow(active_track_ids or set(), protect_id=upload_id)
            self._save_index()
            return dict(record)

    def mark_played(self, track_id: str) -> None:
        with self._lock:
            self._ensure_loaded()
            uid = extract_upload_id(track_id)
            if not uid:
                return
            rec = self._records.get(uid)
            if rec and not rec.get("played"):
                rec["played"] = True
                self._save_index()

    def delete_upload(self, upload_id: str, *, active_track_ids: set[str] | None = None) -> bool:
        with self._lock:
            self._ensure_loaded()
            rec = self._records.get(upload_id)
            if not rec:
                return False
            if active_track_ids and rec["track_id"] in active_track_ids:
                raise UploadMediaError("该文件仍在播放队列中，请先移出队列", status_code=409)
            self._remove_record_file(upload_id)
            self._save_index()
            return True

    def cleanup_unreferenced(
        self,
        active_track_ids: set[str],
        *,
        force_track_ids: set[str] | None = None,
    ) -> int:
        with self._lock:
            self._ensure_loaded()
            removed = 0
            force_uids = {
                uid for tid in (force_track_ids or set()) if (uid := extract_upload_id(tid))
            }
            for uid in list(self._records.keys()):
                rec = self._records.get(uid)
                if not rec:
                    continue
                if rec["track_id"] in active_track_ids:
                    continue
                if rec.get("played") or uid in force_uids:
                    if self._remove_record_file(uid):
                        removed += 1
            if removed:
                self._save_index()
            return removed

    def _evict_overflow(self, active_track_ids: set[str], *, protect_id: str = "") -> None:
        ordered = sorted(
            self._records.values(),
            key=lambda r: str(r.get("uploaded_at") or ""),
        )
        total_bytes = sum(int(r.get("size") or 0) for r in ordered)
        count = len(ordered)
        for rec in ordered:
            if count <= self.max_files and total_bytes <= self.max_total_bytes:
                break
            uid = rec["upload_id"]
            if uid == protect_id or rec["track_id"] in active_track_ids:
                continue
            size = int(rec.get("size") or 0)
            if self._remove_record_file(uid):
                count -= 1
                total_bytes = max(0, total_bytes - size)

    def _remove_record_file(self, upload_id: str) -> bool:
        rec = self._records.get(upload_id)
        if not rec:
            return False
        path = Path(rec["file_path"])
        try:
            if path.exists():
                path.unlink()
        except OSError:
            # File may still be held briefly by ffmpeg on Windows; retry on next cleanup.
            return False
        self._records.pop(upload_id, None)
        return True
