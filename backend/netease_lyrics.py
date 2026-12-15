"""NetEase Cloud Music lyrics parser supporting LRC, TLYRIC, ROMALRC, and YRC word-by-word format."""
from __future__ import annotations

import json
import re
from typing import Any


_LRC_TAG_RE = re.compile(r"\[(\d+):(\d+(?:[.:]\d+)?)\]")
_YRC_LINE_RE = re.compile(r"^\[(\d+),(\d+)\](.*)$")
_YRC_WORD_RE = re.compile(r"\((\d+),(\d+)(?:,\d+)?\)")


def _parse_lrc_timestamp(minutes_str: str, seconds_str: str) -> float | None:
    try:
        minutes = int(minutes_str)
        seconds = float(seconds_str.replace(":", "."))
    except ValueError:
        return None
    if minutes < 0 or seconds < 0:
        return None
    return minutes * 60.0 + seconds


def parse_lrc_lines(lrc: str) -> list[dict[str, Any]]:
    """Parse standard LRC text into sorted `{time, text}` entries."""
    lines: list[dict[str, Any]] = []
    for raw in (lrc or "").splitlines():
        s = raw.strip()
        if not s or not s.startswith("["):
            continue
        matches = list(_LRC_TAG_RE.finditer(s))
        if not matches:
            continue
        text = s[matches[-1].end():].strip()
        for m in matches:
            ts = _parse_lrc_timestamp(m.group(1), m.group(2))
            if ts is None:
                continue
            lines.append({"time": round(ts, 3), "text": text})
    lines.sort(key=lambda item: item["time"])
    return lines


def _parse_yrc_json_metadata(line: str) -> dict[str, Any] | None:
    try:
        obj = json.loads(line)
    except (ValueError, json.JSONDecodeError):
        return None
    if not isinstance(obj, dict):
        return None
    raw_t = obj.get("t")
    chunks = obj.get("c")
    if not isinstance(raw_t, (int, float)) or not isinstance(chunks, list):
        return None
    text = "".join(str(part.get("tx") or "") for part in chunks if isinstance(part, dict)).strip()
    if not text:
        return None
    return {
        "time": round(max(0.0, float(raw_t) / 1000.0), 3),
        "text": text,
    }


def parse_yrc_lines(yrc: str) -> list[dict[str, Any]]:
    """Parse NetEase YRC word-by-word lyrics into sorted structured lines.

    Each timed line has the shape:
        {
            "time": float,            # line start in seconds
            "end_time": float,        # line end in seconds
            "text": str,              # joined line text
            "words": [
                {"start": float, "duration": float, "text": str},
                ...
            ],
        }
    """
    lines: list[dict[str, Any]] = []
    for raw in (yrc or "").splitlines():
        s = raw.strip()
        if not s:
            continue
        if s.startswith("{") and s.endswith("}"):
            meta = _parse_yrc_json_metadata(s)
            if meta is not None:
                lines.append(meta)
            continue

        m = _YRC_LINE_RE.match(s)
        if not m:
            continue
        line_start_ms = int(m.group(1))
        line_dur_ms = int(m.group(2))
        body = m.group(3)

        word_matches = list(_YRC_WORD_RE.finditer(body))
        if not word_matches:
            plain = body.strip()
            if plain:
                lines.append(
                    {
                        "time": round(line_start_ms / 1000.0, 3),
                        "end_time": round((line_start_ms + max(0, line_dur_ms)) / 1000.0, 3),
                        "text": plain,
                    }
                )
            continue

        words: list[dict[str, Any]] = []
        raw_parts: list[str] = []
        for idx, wm in enumerate(word_matches):
            w_start_ms = int(wm.group(1))
            w_dur_ms = int(wm.group(2))
            next_pos = word_matches[idx + 1].start() if idx + 1 < len(word_matches) else len(body)
            token = body[wm.end():next_pos]
            if not token:
                continue
            raw_parts.append(token)
            words.append(
                {
                    "start": round(w_start_ms / 1000.0, 3),
                    "duration": round(max(0.0, w_dur_ms) / 1000.0, 3),
                    "text": token,
                }
            )

        text = "".join(raw_parts).strip()
        if not text:
            continue

        # Trim leading/trailing whitespace from boundary word tokens while preserving internal spaces.
        if words:
            words[0]["text"] = words[0]["text"].lstrip()
            words[-1]["text"] = words[-1]["text"].rstrip()
            words = [w for w in words if w["text"]]

        entry: dict[str, Any] = {
            "time": round(line_start_ms / 1000.0, 3),
            "end_time": round((line_start_ms + max(0, line_dur_ms)) / 1000.0, 3),
            "text": text,
        }
        if words:
            entry["words"] = words
        lines.append(entry)

    lines.sort(key=lambda item: item["time"])
    return lines


def _attach_aux_track(
    primary: list[dict[str, Any]],
    aux: list[dict[str, Any]],
    field: str,
    *,
    tolerance_s: float = 0.55,
) -> None:
    """Align auxiliary LRC lines (translation / romaji) onto primary lines by timestamp."""
    if not primary or not aux:
        return

    aux_nonempty = [row for row in aux if str(row.get("text") or "").strip()]
    if not aux_nonempty:
        return

    used_indices: set[int] = set()
    for line in primary:
        if not str(line.get("text") or "").strip():
            continue
        t = float(line["time"])
        best_idx = -1
        best_diff = tolerance_s + 1e-6
        for idx, cand in enumerate(aux_nonempty):
            if idx in used_indices:
                continue
            diff = abs(float(cand["time"]) - t)
            if diff <= best_diff:
                best_diff = diff
                best_idx = idx
            elif float(cand["time"]) - t > tolerance_s:
                break
        if best_idx >= 0:
            used_indices.add(best_idx)
            line[field] = str(aux_nonempty[best_idx]["text"]).strip()


def parse_netease_lyric_payload(data: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Parse a NetEase `/lyric/new` or `/lyric` payload into structured lyric lines.

    Prefers YRC word-by-word lyrics when available, attaching `ytlrc`/`tlyric`
    as `trans` and `yromalrc`/`romalrc` as `romaji`. Automatically falls back
    to standard `lrc` with `tlyric` and `romalrc`.
    """
    if not isinstance(data, dict):
        return []

    yrc_raw = str(((data.get("yrc") or {}).get("lyric") or "") if isinstance(data.get("yrc"), dict) else "")
    lrc_raw = str(((data.get("lrc") or {}).get("lyric") or "") if isinstance(data.get("lrc"), dict) else "")
    ytlrc_raw = str(((data.get("ytlrc") or {}).get("lyric") or "") if isinstance(data.get("ytlrc"), dict) else "")
    tlyric_raw = str(((data.get("tlyric") or {}).get("lyric") or "") if isinstance(data.get("tlyric"), dict) else "")
    yromalrc_raw = str(((data.get("yromalrc") or {}).get("lyric") or "") if isinstance(data.get("yromalrc"), dict) else "")
    romalrc_raw = str(((data.get("romalrc") or {}).get("lyric") or "") if isinstance(data.get("romalrc"), dict) else "")

    yrc_lines = parse_yrc_lines(yrc_raw) if yrc_raw.strip() else []
    has_timed_words = any(bool(line.get("words")) for line in yrc_lines)

    if has_timed_words:
        lines = yrc_lines
        trans_source = ytlrc_raw if ytlrc_raw.strip() else tlyric_raw
        roma_source = yromalrc_raw if yromalrc_raw.strip() else romalrc_raw
    else:
        lines = parse_lrc_lines(lrc_raw)
        trans_source = tlyric_raw if tlyric_raw.strip() else ytlrc_raw
        roma_source = romalrc_raw if romalrc_raw.strip() else yromalrc_raw

    if trans_source.strip():
        _attach_aux_track(lines, parse_lrc_lines(trans_source), "trans")
    if roma_source.strip():
        _attach_aux_track(lines, parse_lrc_lines(roma_source), "romaji")

    return lines
