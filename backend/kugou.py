"""Direct Kugou Music (酷狗音乐) provider for TSBot.

Request signing, device registration, and KRC lyric decoding are ported from the
MIT-licensed implementations `MakcRe/KuGouMusicApi` (Copyright (c) 2023 MakcRe)
and `ZHANGTIANYAO1/teamspeak-music-bot` (MIT), using Python stdlib + cryptography
with no external API container required.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import random
import re
import time
from typing import Any
from urllib.parse import quote, unquote
import zlib

from cryptography.hazmat.primitives import padding as sym_padding
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding as asym_padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
import httpx

APPID = 1005
CLIENTVER = 20489
SRCAPPID = 2919
USER_AGENT = "Android15-1070-11083-46-0-DiscoveryDRADProtocol-wifi"

SALT_ANDROID = "OIlwieks28dk2k092lksi2UIkp"
SALT_WEB = "NVPh5oo715z5DIWAeQlhMDsWXXQV4hwt"
SALT_SIGNKEY = "57ae12eb6890223e355ccfcb74edf70d"

RSA_PUBLIC_KEY_PEM = (
    "-----BEGIN PUBLIC KEY-----\n"
    "MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQDIAG7QOELSYoIJvTFJhMpe1s/g"
    "bjDJX51HBNnEl5HXqTW6lQ7LC8jr9fWZTwusknp+sVGzwd40MwP6U5yDE27M/X1"
    "+UR4tvOGOqp94TJtQ1EPnWGWXngpeIW5GxoQGao1rmYWAu6oi1z9XkChrsUdC6D"
    "JE5E221wf/4WLFxwAtRQIDAQAB\n"
    "-----END PUBLIC KEY-----"
)

KRC_KEY = bytes([64, 71, 97, 119, 94, 50, 116, 71, 81, 54, 49, 45, 206, 210, 110, 105])

KUGOU_QUALITY_MAP: dict[str, str] = {
    "standard": "128",
    "higher": "320",
    "exhigh": "320",
    "lossless": "flac",
    "hires": "high",
    "128": "128",
    "320": "320",
    "flac": "flac",
    "high": "high",
}

_KRC_LINE_RE = re.compile(r"^\[(\d+),(\d+)\](.*)$")
_KRC_WORD_RE = re.compile(r"<\d+,\d+,\d+>")
_PUBLIC_KEY = serialization.load_pem_public_key(RSA_PUBLIC_KEY_PEM.encode("ascii"))


class KugouError(RuntimeError):
    def __init__(self, message: str, *, code: str = "unknown", status_code: int = 502) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code


def _md5_hex(data: str | bytes) -> str:
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return hashlib.md5(raw).hexdigest()


def _random_string(length: int = 16) -> str:
    pool = "1234567890ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    return "".join(random.choice(pool) for _ in range(length))


def _guid() -> str:
    def seg() -> str:
        return f"{random.randint(0, 0xFFFF):04x}"

    return f"{seg()}{seg()}-{seg()}-{seg()}-{seg()}-{seg()}{seg()}{seg()}"


def calculate_mid(seed: str) -> str:
    return str(int(_md5_hex(seed), 16))


def signature_android(params: dict[str, Any], body: str = "") -> str:
    parts = []
    for k in sorted(params.keys()):
        v = params[k]
        v_str = json.dumps(v, separators=(",", ":"), ensure_ascii=False) if isinstance(v, (dict, list)) else str(v)
        parts.append(f"{k}={v_str}")
    return _md5_hex(f"{SALT_ANDROID}{''.join(parts)}{body}{SALT_ANDROID}")


def signature_web(params: dict[str, Any]) -> str:
    parts = sorted(f"{k}={params[k]}" for k in params.keys())
    return _md5_hex(f"{SALT_WEB}{''.join(parts)}{SALT_WEB}")


def sign_key(song_hash: str, mid: str, userid: str | int, appid: int = APPID) -> str:
    return _md5_hex(f"{song_hash}{SALT_SIGNKEY}{appid}{mid}{userid or 0}")


def sign_params_key(data: str | int) -> str:
    return _md5_hex(f"{APPID}{SALT_ANDROID}{CLIENTVER}{data}")


def playlist_aes_encrypt(obj: Any) -> tuple[str, str]:
    key = _random_string(6).lower()
    digest = _md5_hex(key)
    enc_key = digest[:16].encode("utf-8")
    iv = digest[16:32].encode("utf-8")
    plain = json.dumps(obj, separators=(",", ":"), ensure_ascii=False) if isinstance(obj, (dict, list)) else str(obj)
    padder = sym_padding.PKCS7(128).padder()
    padded = padder.update(plain.encode("utf-8")) + padder.finalize()
    cipher = Cipher(algorithms.AES(enc_key), modes.CBC(iv))
    encryptor = cipher.encryptor()
    encrypted = encryptor.update(padded) + encryptor.finalize()
    return key, base64.b64encode(encrypted).decode("ascii")


def playlist_aes_decrypt(raw_bytes: bytes, key: str) -> Any:
    digest = _md5_hex(key)
    enc_key = digest[:16].encode("utf-8")
    iv = digest[16:32].encode("utf-8")
    cipher = Cipher(algorithms.AES(enc_key), modes.CBC(iv))
    decryptor = cipher.decryptor()
    padded = decryptor.update(raw_bytes) + decryptor.finalize()
    unpadder = sym_padding.PKCS7(128).unpadder()
    plain = (unpadder.update(padded) + unpadder.finalize()).decode("utf-8", errors="replace")
    try:
        return json.loads(plain)
    except json.JSONDecodeError:
        return plain


def rsa_encrypt2(obj: Any) -> str:
    plain = json.dumps(obj, separators=(",", ":"), ensure_ascii=False) if isinstance(obj, (dict, list)) else str(obj)
    encrypted = _PUBLIC_KEY.encrypt(plain.encode("utf-8"), asym_padding.PKCS1v15())
    return encrypted.hex()


def decode_krc(b64_content: str) -> str:
    try:
        raw = base64.b64decode(b64_content)
        if len(raw) <= 4:
            return ""
        payload = raw[4:]
        xored = bytes(b ^ KRC_KEY[i % len(KRC_KEY)] for i, b in enumerate(payload))
        return zlib.decompress(xored).decode("utf-8", errors="replace")
    except Exception:
        return ""


def krc_to_lrc(krc: str) -> str:
    out: list[str] = []
    for line in (krc or "").splitlines():
        m = _KRC_LINE_RE.match(line)
        if m:
            start_ms = int(m.group(1))
            mm = start_ms // 60000
            ss = (start_ms % 60000) // 1000
            cs = (start_ms % 1000) // 10
            text = _KRC_WORD_RE.sub("", m.group(3))
            out.append(f"[{mm:02d}:{ss:02d}.{cs:02d}]{text}")
        else:
            out.append(_KRC_WORD_RE.sub("", line))
    return "\n".join(out)


def make_kugou_song_id(song_hash: str, album_audio_id: Any = 0, album_id: Any = 0) -> str:
    return f"{str(song_hash or '').strip().lower()}|{album_audio_id or 0}|{album_id or 0}"


def parse_kugou_song_id(song_id: str) -> tuple[str, str, str]:
    parts = str(song_id or "").split("|")
    song_hash = (parts[0] if len(parts) > 0 else "").strip().lower()
    album_audio_id = (parts[1] if len(parts) > 1 else "0").strip() or "0"
    album_id = (parts[2] if len(parts) > 2 else "0").strip() or "0"
    return song_hash, album_audio_id, album_id


def _first_str(*values: Any) -> str:
    for v in values:
        if v is None:
            continue
        s = str(v)
        if s != "":
            return s
    return ""


def _safe_int(value: Any, default: int = 0) -> int:
    if isinstance(value, bool) or value is None:
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return default


def _safe_float(value: Any, default: float = 0.0) -> float:
    if isinstance(value, bool) or value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _fix_cover(url: str) -> str:
    if not url:
        return ""
    return url.replace("{size}", "240").replace("http://", "https://", 1)


def _split_filename(filename: str) -> tuple[str, str]:
    idx = filename.find(" - ")
    if idx < 0:
        return "", filename.strip()
    return filename[:idx].strip(), filename[idx + 3:].strip()


def map_kugou_song(raw: dict[str, Any]) -> dict[str, Any] | None:
    base = raw.get("base") if isinstance(raw.get("base"), dict) else {}
    audio_info = raw.get("audio_info") if isinstance(raw.get("audio_info"), dict) else {}
    album_info = raw.get("album_info") if isinstance(raw.get("album_info"), dict) else {}
    albuminfo = raw.get("albuminfo") if isinstance(raw.get("albuminfo"), dict) else {}
    trans_param = raw.get("trans_param") if isinstance(raw.get("trans_param"), dict) else {}

    song_hash = _first_str(raw.get("hash"), raw.get("FileHash"), audio_info.get("hash")).lower()
    if not song_hash:
        return None
    album_audio_id = _first_str(
        raw.get("album_audio_id"),
        raw.get("MixSongID"),
        raw.get("mixsongid"),
        raw.get("audio_id"),
        base.get("album_audio_id"),
    ) or "0"
    album_id = _first_str(raw.get("album_id"), raw.get("AlbumID"), base.get("album_id")) or "0"

    fb_artist, fb_name = _split_filename(_first_str(raw.get("filename"), raw.get("FileName"), raw.get("name")))
    name = _first_str(raw.get("songname"), raw.get("SongName"), base.get("audio_name"), fb_name).strip() or "未知歌曲"
    artist = _first_str(raw.get("singername"), raw.get("SingerName"), base.get("author_name"), fb_artist).strip() or "未知歌手"
    album = _first_str(
        raw.get("album_name"),
        raw.get("AlbumName"),
        base.get("album_name"),
        album_info.get("album_name"),
        albuminfo.get("name"),
    ).strip()

    if audio_info.get("duration") is not None:
        duration_ms = int(round(_safe_float(audio_info["duration"])))
    elif audio_info.get("timelength") is not None:
        duration_ms = int(round(_safe_float(audio_info["timelength"])))
    elif raw.get("timelen") is not None:
        duration_ms = int(round(_safe_float(raw["timelen"])))
    else:
        sec = _safe_float(raw.get("duration") or raw.get("Duration") or 0)
        duration_ms = int(round(sec * 1000)) if sec > 0 else 0

    cover_url = _fix_cover(
        _first_str(
            raw.get("sizable_cover"),
            raw.get("album_sizable_cover"),
            raw.get("cover"),
            trans_param.get("union_cover"),
        )
    )
    return {
        "id": make_kugou_song_id(song_hash, album_audio_id, album_id),
        "hash": song_hash,
        "name": name,
        "artist": artist,
        "album": album,
        "duration_ms": duration_ms if duration_ms > 0 else None,
        "cover_url": cover_url,
        "source": "kugou",
    }


def map_kugou_playlist(raw: dict[str, Any]) -> dict[str, Any] | None:
    gid = _first_str(raw.get("global_collection_id"), raw.get("gid")).strip()
    if not gid:
        return None
    name = _first_str(raw.get("name"), raw.get("specialname"), raw.get("list_name")).strip() or "未知歌单"
    cover = _fix_cover(_first_str(raw.get("pic"), raw.get("imgurl"), raw.get("flexible_cover"), raw.get("cover"), raw.get("img")))
    count = _safe_int(
        raw.get("count") or raw.get("songcount") or raw.get("song_count") or raw.get("total"),
        0,
    )
    return {
        "id": gid,
        "name": name,
        "cover_url": cover,
        "song_count": count,
        "source": "kugou",
    }


class KugouClient:
    def __init__(self) -> None:
        self._guid = _md5_hex(_guid())
        self._mid = calculate_mid(self._guid)
        self._cookie: dict[str, str] = {}
        self._dfid_lock = asyncio.Lock()
        self._quality = "320"

    def set_quality(self, quality: str) -> None:
        self._quality = KUGOU_QUALITY_MAP.get(str(quality or "").strip().lower(), "320")

    def get_quality(self) -> str:
        return self._quality

    def set_cookie(self, cookie_str: str) -> None:
        parsed: dict[str, str] = {}
        for part in (cookie_str or "").split(";"):
            if "=" not in part:
                continue
            k, v = part.split("=", 1)
            k = k.strip()
            v = v.strip()
            if k and k.lower() not in {"path", "domain", "expires", "max-age", "httponly", "secure", "samesite"}:
                parsed[k] = v
        self._cookie = parsed

    def get_cookie(self) -> str:
        return "; ".join(f"{k}={v}" for k, v in self._cookie.items())

    def get_auth_status(self) -> dict[str, Any]:
        token = self._cookie.get("token") or ""
        userid = self._cookie.get("userid") or ""
        if not token or not userid or userid == "0":
            return {"logged_in": False, "nickname": "", "userid": ""}
        raw_nick = self._cookie.get("nickname") or ""
        try:
            nick = unquote(raw_nick) if raw_nick else "酷狗用户"
        except Exception:
            nick = raw_nick or "酷狗用户"
        return {"logged_in": True, "nickname": nick, "userid": userid}

    async def _request(
        self,
        method: str,
        url: str,
        *,
        base_url: str = "https://gateway.kugou.com",
        params: dict[str, Any] | None = None,
        data: Any = None,
        x_router: str = "",
        encrypt_type: str = "android",
        encrypt_key: bool = False,
        clear_default_params: bool = False,
        extra_headers: dict[str, str] | None = None,
        dfid_override: str = "",
        raw_response: bool = False,
    ) -> Any:
        dfid = dfid_override or self._cookie.get("dfid") or "-"
        token = self._cookie.get("token") or ""
        userid = self._cookie.get("userid") or "0"
        clienttime = int(time.time())

        if clear_default_params:
            req_params = dict(params or {})
        else:
            req_params = {
                "dfid": dfid,
                "mid": self._mid,
                "uuid": "-",
                "appid": APPID,
                "clientver": CLIENTVER,
                "clienttime": clienttime,
            }
            if token:
                req_params["token"] = token
            if userid and userid != "0":
                req_params["userid"] = userid
            req_params.update(params or {})

        if encrypt_key:
            req_params["key"] = sign_key(str(req_params.get("hash") or ""), self._mid, userid, APPID)

        if isinstance(data, (dict, list)):
            body_str = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
            content: bytes | str | None = body_str
        elif isinstance(data, bytes):
            body_str = ""
            content = data
        elif data is not None:
            body_str = str(data)
            content = body_str
        else:
            body_str = ""
            content = None

        if "signature" not in req_params:
            req_params["signature"] = (
                signature_web(req_params) if encrypt_type == "web" else signature_android(req_params, body_str)
            )

        headers = {
            "User-Agent": USER_AGENT,
            "dfid": dfid,
            "clienttime": str(clienttime),
            "mid": self._mid,
            "kg-rc": "1",
            "kg-thash": "5d816a0",
            "kg-rec": "1",
            "kg-rf": "B9EDA08A64250DEFFBCADDEE00F8F25F",
        }
        if x_router:
            headers["x-router"] = x_router
        if isinstance(data, (dict, list)):
            headers["Content-Type"] = "application/json"
        if extra_headers:
            headers.update(extra_headers)

        async with httpx.AsyncClient(timeout=12.0) as client:
            res = await client.request(
                method,
                f"{base_url}{url}",
                params=req_params,
                content=content.encode("utf-8") if isinstance(content, str) else content,
                headers=headers,
            )
            res.raise_for_status()
            if raw_response:
                return res.content
            return res.json()

    async def ensure_dfid(self) -> None:
        if self._cookie.get("dfid"):
            return
        async with self._dfid_lock:
            if self._cookie.get("dfid"):
                return
            try:
                await self._register_dev()
            except Exception:
                pass

    async def _register_dev(self) -> None:
        data_map = {
            "availableRamSize": 4983533568,
            "availableRomSize": 48114719,
            "availableSDSize": 48114717,
            "basebandVer": "",
            "batteryLevel": 100,
            "batteryStatus": 3,
            "brand": "Redmi",
            "buildSerial": "unknown",
            "device": "marble",
            "imei": self._guid,
            "imsi": "",
            "manufacturer": "Xiaomi",
            "uuid": self._guid,
        }
        aes_key, aes_str = playlist_aes_encrypt(data_map)
        p = rsa_encrypt2({"aes": aes_key, "uid": self._cookie.get("userid") or 0, "token": self._cookie.get("token") or ""})
        raw = await self._request(
            "POST",
            "/risk/v2/r_register_dev",
            base_url="https://userservice.kugou.com",
            params={"part": 1, "platid": 1, "p": p},
            data=aes_str,
            encrypt_type="android",
            raw_response=True,
        )
        decoded = playlist_aes_decrypt(raw, aes_key)
        if isinstance(decoded, dict) and decoded.get("status") == 1:
            dfid = (decoded.get("data") or {}).get("dfid")
            if dfid:
                self._cookie["dfid"] = str(dfid)

    async def search(self, keywords: str, *, limit: int = 20, page: int = 1) -> dict[str, Any]:
        q = (keywords or "").strip()
        if not q:
            return {"songs": [], "total": 0, "has_more": False}
        async with httpx.AsyncClient(timeout=10.0, headers={"User-Agent": USER_AGENT}) as client:
            res = await client.get(
                "http://mobilecdn.kugou.com/api/v3/search/song",
                params={"format": "json", "keyword": q, "page": max(1, page), "pagesize": max(1, min(50, limit)), "showtype": 1},
            )
            res.raise_for_status()
            body = res.json()
        data = body.get("data") if isinstance(body, dict) and isinstance(body.get("data"), dict) else {}
        info = data.get("info") if isinstance(data.get("info"), list) else []
        songs = [mapped for raw in info if isinstance(raw, dict) and (mapped := map_kugou_song(raw))]
        total = _safe_int(data.get("total"), len(songs))
        return {"songs": songs, "total": total, "has_more": page * limit < total}

    async def get_song_url(self, song_id: str, *, quality: str | None = None) -> str:
        song_hash, album_audio_id, album_id = parse_kugou_song_id(song_id)
        if not song_hash:
            raise KugouError("无效的酷狗歌曲 ID", status_code=400)
        await self.ensure_dfid()
        q = KUGOU_QUALITY_MAP.get(str(quality or "").strip().lower(), self._quality) if quality else self._quality
        data = await self._request(
            "GET",
            "/v5/url",
            x_router="trackercdn.kugou.com",
            encrypt_key=True,
            dfid_override=self._cookie.get("dfid") or _random_string(24),
            params={
                "album_id": int(album_id) if album_id.isdigit() else 0,
                "area_code": 1,
                "hash": song_hash,
                "ssa_flag": "is_fromtrack",
                "version": 11430,
                "page_id": 151369488,
                "quality": q,
                "album_audio_id": int(album_audio_id) if album_audio_id.isdigit() else 0,
                "behavior": "play",
                "pid": 2,
                "cmd": 26,
                "pidversion": 3001,
                "IsFreePart": 0,
                "ppage_id": "463467626,350369493,788954147",
                "cdnBackup": 1,
                "module": "",
                "clientver": 11430,
            },
        )
        if isinstance(data, dict) and str(data.get("errcode")) == "20028":
            raise KugouError("酷狗接口要求完成风控验证（errcode 20028），请检查账号或网络出口", code="verification_required", status_code=429)
        urls = list(data.get("url") or []) if isinstance(data, dict) and isinstance(data.get("url"), list) else []
        backup = list(data.get("backupUrl") or []) if isinstance(data, dict) and isinstance(data.get("backupUrl"), list) else []
        for candidate in [*urls, *backup]:
            if isinstance(candidate, str) and candidate.strip():
                return candidate.strip()
        raise KugouError("酷狗未返回可播放链接（可能需要 VIP 或登录态）", status_code=502)

    async def get_lyrics_lrc(self, song_id: str) -> str:
        song_hash, _, _ = parse_kugou_song_id(song_id)
        if not song_hash:
            return ""
        try:
            search = await self._request(
                "GET",
                "/v1/search",
                base_url="https://lyrics.kugou.com",
                clear_default_params=True,
                params={
                    "album_audio_id": 0,
                    "appid": APPID,
                    "clientver": CLIENTVER,
                    "duration": 0,
                    "hash": song_hash,
                    "keyword": "",
                    "lrctxt": 1,
                    "man": "no",
                },
            )
            candidates = (search or {}).get("candidates") or []
            if not candidates or not isinstance(candidates[0], dict):
                return ""
            cand = candidates[0]
            cid = cand.get("id")
            accesskey = cand.get("accesskey")
            if not cid or not accesskey:
                return ""
            dl = await self._request(
                "GET",
                "/download",
                base_url="https://lyrics.kugou.com",
                clear_default_params=True,
                params={"ver": 1, "client": "android", "id": cid, "accesskey": accesskey, "fmt": "krc", "charset": "utf8"},
            )
            content = (dl or {}).get("content")
            if not content:
                return ""
            is_plain = (dl or {}).get("fmt") == "lrc" or int((dl or {}).get("contenttype") or 0) != 0
            if is_plain:
                return base64.b64decode(content).decode("utf-8", errors="replace")
            return krc_to_lrc(decode_krc(content))
        except Exception:
            return ""

    async def get_recommend_playlists(self) -> list[dict[str, Any]]:
        try:
            ts = str(int(time.time()))
            data = await self._request(
                "POST",
                "/v2/special_recommend",
                x_router="specialrec.service.kugou.com",
                data={
                    "appid": APPID,
                    "mid": self._mid,
                    "clientver": CLIENTVER,
                    "platform": "android",
                    "clienttime": ts,
                    "userid": self._cookie.get("userid") or 0,
                    "module_id": 1,
                    "page": 1,
                    "pagesize": 30,
                    "key": sign_params_key(ts),
                    "special_recommend": {
                        "withtag": 1,
                        "withsong": 1,
                        "sort": 1,
                        "ugc": 1,
                        "is_selected": 0,
                        "withrecommend": 1,
                        "area_code": 1,
                        "categoryid": 0,
                    },
                    "req_multi": 1,
                    "retrun_min": 5,
                    "return_special_falg": 1,
                },
            )
            d = (data or {}).get("data") or {}
            raw_list = d if isinstance(d, list) else (d.get("special_list") or d.get("info") or d.get("list") or d.get("special") or [])
            return [pl for item in raw_list if isinstance(item, dict) and (pl := map_kugou_playlist(item))]
        except Exception:
            return []

    async def get_playlist_songs(self, playlist_id: str, *, max_pages: int = 8) -> list[dict[str, Any]]:
        page_size = 30
        out: list[dict[str, Any]] = []
        for idx in range(max_pages):
            data = await self._request(
                "GET",
                "/pubsongs/v2/get_other_list_file_nofilt",
                params={
                    "area_code": 1,
                    "begin_idx": idx * page_size,
                    "plat": 1,
                    "type": 1,
                    "mode": 1,
                    "personal_switch": 1,
                    "extend_fields": "abtags,hot_cmt,popularization",
                    "pagesize": page_size,
                    "global_collection_id": playlist_id,
                },
            )
            d = (data or {}).get("data") or {}
            raw_list = d.get("songs") or d.get("info") or (data or {}).get("songs") or []
            if not isinstance(raw_list, list):
                break
            for item in raw_list:
                if isinstance(item, dict) and (mapped := map_kugou_song(item)):
                    out.append(mapped)
            if len(raw_list) < page_size:
                break
        return out

    async def get_personal_fm(self) -> list[dict[str, Any]]:
        try:
            now_ms = int(time.time() * 1000)
            payload: dict[str, Any] = {
                "appid": APPID,
                "clienttime": now_ms,
                "mid": self._mid,
                "action": "play",
                "recommend_source_locked": 0,
                "song_pool_id": 0,
                "callerid": 0,
                "m_type": 1,
                "platform": "ios",
                "area_code": 1,
                "remain_songcnt": 0,
                "clientver": CLIENTVER,
                "is_overplay": 0,
                "mode": "normal",
                "fakem": "ca981cfc583a4c37f28d2d49000013c16a0a",
                "key": sign_params_key(now_ms),
            }
            uid = self._cookie.get("userid")
            if uid and uid != "0":
                payload["userid"] = uid
                payload["kguid"] = uid
            if self._cookie.get("token"):
                payload["token"] = self._cookie["token"]
            data = await self._request("POST", "/v2/personal_recommend", x_router="persnfm.service.kugou.com", data=payload)
            d = (data or {}).get("data") or {}
            raw_list = d.get("song_list") or d.get("songs") or []
            return [mapped for item in raw_list if isinstance(item, dict) and (mapped := map_kugou_song(item))]
        except Exception:
            return []

    async def get_qr_code(self) -> dict[str, str]:
        data = await self._request(
            "GET",
            "/v2/qrcode",
            base_url="https://login-user.kugou.com",
            encrypt_type="web",
            params={
                "appid": 1001,
                "type": 1,
                "plat": 4,
                "qrcode_txt": "https://h5.kugou.com/apps/loginQRCode/html/index.html?appid=1005&",
                "srcappid": SRCAPPID,
            },
        )
        key = str(((data or {}).get("data") or {}).get("qrcode") or "")
        qr_url = f"https://h5.kugou.com/apps/loginQRCode/html/index.html?qrcode={key}" if key else ""
        qr_image_base64 = ""
        if qr_url:
            try:
                import io
                import qrcode

                img = qrcode.make(qr_url)
                buf = io.BytesIO()
                img.save(buf, format="PNG")
                qr_image_base64 = base64.b64encode(buf.getvalue()).decode("ascii")
            except Exception:
                qr_image_base64 = ""
        return {
            "key": key,
            "qr_url": qr_url,
            "qr_image_base64": qr_image_base64,
        }

    async def check_qr_status(self, key: str) -> dict[str, Any]:
        try:
            data = await self._request(
                "GET",
                "/v2/get_userinfo_qrcode",
                base_url="https://login-user.kugou.com",
                encrypt_type="web",
                params={"plat": 4, "appid": APPID, "srcappid": SRCAPPID, "qrcode": key},
            )
            info = (data or {}).get("data") or {}
            status = _safe_int(info.get("status"), 0)
            if status == 4:
                if info.get("token"):
                    self._cookie["token"] = str(info["token"])
                if info.get("userid"):
                    self._cookie["userid"] = str(info["userid"])
                if info.get("nickname"):
                    self._cookie["nickname"] = quote(str(info["nickname"]), safe="")
                return {"status": "confirmed", **self.get_auth_status()}
            if status == 2:
                return {"status": "scanned"}
            if status == 1:
                return {"status": "waiting"}
            return {"status": "expired"}
        except Exception:
            return {"status": "expired"}
