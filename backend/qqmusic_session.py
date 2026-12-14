from __future__ import annotations

import asyncio
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import re
import time
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse
import uuid

import httpx

from .logger import logger

QR_HOST = "https://ssl.ptlogin2.qq.com"
REFERER = "https://xui.ptlogin2.qq.com/"
QQ_JUMP = "https://graph.qq.com/oauth2.0/login_jump"
MUSIC_REDIRECT = "https://y.qq.com/portal/wx_redirect.html"
APP_ID = "100497308"
AUTH_REJECTED_CODES = frozenset({1000, 104400, 104401, 20261, 20272, 20274, 20277, 20278, 20279, 20450})
RATE_LIMITED_CODES = frozenset({104604, 2001})

_TOKEN_RE = re.compile(r"^[\x21-\x3a\x3c-\x7e]+$")
_DAY_SECONDS = 24 * 3600
_MIN_REFRESH_LEAD_SECONDS = 3600
_MIN_SCHEDULE_SECONDS = 300
_RETRY_BACKOFF_SECONDS = (900, 1800, 3600, 7200, 21600)


def _clean_token(value: Any) -> str:
    if isinstance(value, str) and _TOKEN_RE.match(value):
        return value
    return ""


def _positive_int(value: Any) -> int:
    if isinstance(value, bool):
        return 0
    if isinstance(value, str) and value.isdigit():
        value = int(value)
    if isinstance(value, int) and value > 0:
        return value
    return 0


def _opt_int(value: Any) -> int | None:
    """Parse an optional integer from the upstream JSON (numbers or numeric strings)."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        text = value.strip()
        if text.lstrip("-").isdigit():
            return int(text)
    return None


def _hash33(value: str, seed: int = 5381) -> int:
    h = seed
    for ch in value:
        h = ((h * 33) + ord(ch)) & 0xFFFFFFFF
    return h & 0x7FFFFFFF


def _iso_from_ts(ts: float | None) -> str | None:
    if ts is None or ts <= 0:
        return None
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


@dataclass
class QQCredential:
    musicid: int
    musickey: str
    openid: str = ""
    access_token: str = ""
    refresh_token: str = ""
    refresh_key: str = ""
    expired_at: int = 0
    musickey_create_time: int = 0
    key_expires_in: int = 0

    def has_renewal_material(self) -> bool:
        return bool(self.refresh_key or (self.openid and self.access_token and self.refresh_token))

    def playback_cookie(self) -> str:
        return (
            f"uin={self.musicid}; qqmusic_uin={self.musicid}; "
            f"qm_keyst={self.musickey}; qqmusic_key={self.musickey}; "
            f"login_type=2; tmeLoginType=2"
        )

    def expiry_timestamp(self) -> float | None:
        if self.musickey_create_time > 0 and self.key_expires_in > 0:
            return float(self.musickey_create_time + self.key_expires_in)
        return None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def parse_qq_credential(value: Any, previous: QQCredential | None = None) -> QQCredential | None:
    if not isinstance(value, dict):
        return None
    login_type = value.get("loginType", value.get("login_type"))
    if login_type is not None and str(login_type) != "2":
        return None
    musicid = _positive_int(value.get("musicid")) or _positive_int(value.get("str_musicid"))
    musickey = _clean_token(value.get("musickey"))
    if not musicid or not musickey:
        return None
    same_account = previous if (previous and previous.musicid == musicid) else None
    same_key = same_account if (same_account and same_account.musickey == musickey) else None
    return QQCredential(
        musicid=musicid,
        musickey=musickey,
        openid=_clean_token(value.get("openid") or (same_account.openid if same_account else "")),
        access_token=_clean_token(value.get("access_token") or (same_account.access_token if same_account else "")),
        refresh_token=_clean_token(value.get("refresh_token") or (same_account.refresh_token if same_account else "")),
        # A renewal response may omit refresh_key when it is not rotated. Keep the
        # material of the same account instead of silently losing the ability to renew.
        refresh_key=_clean_token(value.get("refresh_key")) or (
            same_account.refresh_key if same_account else ""
        ),
        expired_at=_positive_int(value.get("expired_at")) or (same_account.expired_at if same_account else 0),
        musickey_create_time=(
            _positive_int(value.get("musickeyCreateTime", value.get("musickey_create_time")))
            or (same_key.musickey_create_time if same_key else 0)
        ),
        key_expires_in=(
            _positive_int(value.get("keyExpiresIn", value.get("key_expires_in")))
            or (same_key.key_expires_in if same_key else 0)
        ),
    )


def _extract_set_cookies(headers: httpx.Headers) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw in headers.get_list("set-cookie"):
        pair = raw.split(";", 1)[0]
        if "=" not in pair:
            continue
        k, v = pair.split("=", 1)
        k = k.strip()
        v = _clean_token(v.strip())
        if k and v:
            out[k] = v
    return out


class QQOAuthRefreshClient:
    """Handles QQ Music OAuth exchange (from QR redirect) and credential renewal."""

    async def _musicu(
        self,
        module: str,
        method: str,
        param: dict[str, Any],
        credential: QQCredential | None = None,
    ) -> tuple[int, Any, dict[str, str]]:
        g_tk = str(_hash33(credential.musickey if credential else "", 5381))
        comm: dict[str, Any] = {
            "ct": "24",
            "cv": "4747474",
            "platform": "yqq.json",
            "chid": "0",
            "uin": str(credential.musicid if credential else 0),
            "g_tk": g_tk,
            "g_tk_new_20200303": g_tk,
            "format": "json",
            "inCharset": "utf-8",
            "outCharset": "utf-8",
            "notice": "0",
            "need_new_code": "1",
            "tmeLoginType": "2",
        }
        if credential is not None:
            # Real clients send the current login state in comm as well; keep the
            # renewal request consistent with the credential it is trying to renew.
            comm["authst"] = credential.musickey
            comm["qq"] = str(credential.musicid)
        payload = {
            "comm": comm,
            "req_0": {
                "module": module,
                "method": method,
                "param": param,
            },
        }
        async with httpx.AsyncClient(timeout=12, follow_redirects=False) as client:
            res = await client.post(
                "https://u.y.qq.com/cgi-bin/musicu.fcg",
                json=payload,
                headers={"Referer": "https://y.qq.com/"},
            )
            if res.status_code == 429:
                return 429, None, {}
            try:
                body = res.json() if res.content else {}
            except ValueError:
                return -1, None, {}
            if not isinstance(body, dict):
                return -1, None, {}
            req0 = body.get("req_0") if isinstance(body.get("req_0"), dict) else {}
            outer_code = _opt_int(body.get("code"))
            inner_code = _opt_int(req0.get("code")) if req0 else None
            if inner_code is not None and (inner_code != 0 or outer_code in (None, 0)):
                code_int = inner_code
            elif outer_code is not None:
                code_int = outer_code
            elif inner_code is not None:
                code_int = inner_code
            else:
                code_int = -1
            return code_int, req0.get("data"), _extract_set_cookies(res.headers)

    async def authorize_from_redirect(self, redirect_url: str) -> QQCredential | None:
        parsed = urlparse(redirect_url or "")
        qs = parse_qs(parsed.query)
        uin = (qs.get("uin") or [""])[0].strip()
        sigx = (qs.get("ptsigx") or [""])[0].strip()
        if not re.fullmatch(r"o?\d+", uin) or not sigx:
            return None

        async with httpx.AsyncClient(timeout=12, follow_redirects=False) as client:
            checked = await client.get(
                "https://ssl.ptlogin2.graph.qq.com/check_sig",
                params={
                    "daid": "383",
                    "pt_3rd_aid": APP_ID,
                    "uin": uin,
                    "ptsigx": sigx,
                    "pttype": "1",
                    "service": "ptqrlogin",
                    "nodirect": "0",
                    "s_url": QQ_JUMP,
                    "ptlang": "2052",
                    "ptredirect": "100",
                    "aid": "716027609",
                    "j_later": "0",
                    "low_login_hour": "0",
                    "regmaster": "0",
                    "pt_login_type": "3",
                    "pt_aid": "0",
                    "pt_aaid": "16",
                    "pt_light": "0",
                },
                headers={"Referer": REFERER},
            )
            cookies = _extract_set_cookies(checked.headers)
            p_skey = cookies.get("p_skey")
            if not p_skey:
                return None

            cookie_header = "; ".join(f"{k}={v}" for k, v in cookies.items())
            authorized = await client.post(
                "https://graph.qq.com/oauth2.0/authorize",
                data={
                    "response_type": "code",
                    "client_id": APP_ID,
                    "redirect_uri": f"{MUSIC_REDIRECT}?login_type=1&surl=https://y.qq.com/",
                    "scope": "get_user_info,get_app_friends",
                    "state": "state",
                    "switch": "",
                    "from_ptlogin": "1",
                    "src": "1",
                    "update_auth": "1",
                    "openapi": "1010_1030",
                    "g_tk": str(_hash33(p_skey, 5381)),
                    "auth_time": str(int(time.time() * 1000)),
                    "ui": str(uuid.uuid4()),
                },
                headers={"Cookie": cookie_header},
            )
            location = authorized.headers.get("location") or ""
            if not location:
                return None
            cb = urlparse(location)
            if f"{cb.scheme}://{cb.netloc}{cb.path}" != MUSIC_REDIRECT:
                return None
            code = (parse_qs(cb.query).get("code") or [""])[0].strip()
            if not code:
                return None

        code_int, data, resp_cookies = await self._musicu("QQConnectLogin.LoginServer", "QQLogin", {"code": code})
        if code_int != 0:
            return None
        return parse_qq_credential(data) or parse_qq_credential({
            "musicid": resp_cookies.get("qqmusic_uin") or uin.lstrip("o"),
            "musickey": resp_cookies.get("qqmusic_key") or resp_cookies.get("qm_keyst") or "",
        })

    async def refresh(self, credential: QQCredential) -> tuple[str, QQCredential | None]:
        try:
            code, data, _ = await self._musicu(
                "music.login.LoginServer",
                "Login",
                {
                    "openid": credential.openid,
                    "access_token": credential.access_token,
                    "refresh_token": credential.refresh_token,
                    "expired_in": credential.expired_at,
                    "musicid": credential.musicid,
                    "musickey": credential.musickey,
                    "refresh_key": credential.refresh_key,
                    "loginMode": 2,
                },
                credential,
            )
        except httpx.HTTPError:
            return "upstream_error", None
        except Exception:
            return "upstream_error", None

        if code == 429 or code in RATE_LIMITED_CODES:
            return "rate_limited", None
        if code in AUTH_REJECTED_CODES:
            return "reauth_required", None
        if code == 0:
            refreshed = parse_qq_credential(data, credential)
            # Never silently adopt a credential issued for another account.
            if refreshed is not None and refreshed.musicid == credential.musicid:
                return "refreshed", refreshed
        return "upstream_error", None


class QQManagedSession:
    """Tracks QQ Music credential renewal state and schedules background refresh."""

    def __init__(
        self,
        *,
        refresh_client: QQOAuthRefreshClient | None = None,
        on_persist: Callable[[dict[str, Any]], None] | None = None,
        on_cookie_applied: Callable[[str], None] | None = None,
        now_fn: Callable[[], float] | None = None,
        auto_renew_enabled: bool = True,
    ) -> None:
        self._client = refresh_client or QQOAuthRefreshClient()
        self._on_persist = on_persist
        self._on_cookie_applied = on_cookie_applied
        self._now = now_fn or time.time
        self._auto_renew_enabled = bool(auto_renew_enabled)

        self._cookie: str = ""
        self._credential: QQCredential | None = None
        self._reauth_required: bool = False
        self._authorized_at: float | None = None
        self._last_refresh_at: float | None = None
        self._next_refresh_at: float | None = None
        self._last_error: str = ""
        self._failures: int = 0
        self._lock = asyncio.Lock()
        self._task: asyncio.Task[None] | None = None

    def load_state(self, record: dict[str, Any] | None, *, fallback_cookie: str = "") -> None:
        if isinstance(record, dict) and record:
            self._cookie = str(record.get("cookie") or "").strip()
            self._credential = parse_qq_credential(record.get("credential"))
            self._reauth_required = bool(record.get("reauth_required"))
            self._authorized_at = self._safe_ts(record.get("authorized_at"))
            self._last_refresh_at = self._safe_ts(record.get("last_refresh_at"))
            self._last_error = str(record.get("last_error") or "")
            # Keep backoff across restarts so a rate-limited account does not get
            # hammered again immediately after every service restart.
            self._failures = max(0, _opt_int(record.get("failures")) or 0)
        elif fallback_cookie:
            self._cookie = fallback_cookie.strip()
            self._credential = None
            self._reauth_required = False
            self._authorized_at = None
            self._last_refresh_at = None
            self._last_error = ""
            self._failures = 0
        else:
            self._cookie = ""
            self._credential = None
            self._reauth_required = False
            self._authorized_at = None
            self._last_refresh_at = None
            self._last_error = ""
            self._failures = 0
        self._recompute_next_refresh()

    @staticmethod
    def _safe_ts(val: Any) -> float | None:
        if isinstance(val, (int, float)) and val > 0:
            return float(val)
        return None

    def export_state(self) -> dict[str, Any]:
        return {
            "version": 1,
            "cookie": self._cookie,
            "credential": self._credential.to_dict() if self._credential else None,
            "reauth_required": self._reauth_required,
            "authorized_at": self._authorized_at,
            "last_refresh_at": self._last_refresh_at,
            "last_error": self._last_error,
            "failures": self._failures,
        }

    def set_auto_renew_enabled(self, enabled: bool) -> None:
        enabled = bool(enabled)
        if enabled == self._auto_renew_enabled:
            return
        self._auto_renew_enabled = enabled
        self._recompute_next_refresh()
        self._reschedule_task()

    def apply_credential(self, credential: QQCredential) -> str:
        now = self._now()
        self._credential = credential
        self._cookie = credential.playback_cookie()
        self._reauth_required = False
        self._authorized_at = now
        self._last_refresh_at = now
        self._last_error = ""
        self._failures = 0
        self._recompute_next_refresh()
        self._persist()
        if self._on_cookie_applied:
            self._on_cookie_applied(self._cookie)
        self._reschedule_task()
        return self._cookie

    def apply_manual_cookie(self, cookie: str, *, persist: bool = True, notify_cookie: bool = True) -> None:
        self._cookie = (cookie or "").strip()
        self._credential = None
        self._reauth_required = False
        self._authorized_at = self._now() if self._cookie else None
        self._last_refresh_at = None
        self._next_refresh_at = None
        self._last_error = ""
        self._failures = 0
        if persist:
            self._persist()
        if notify_cookie and self._on_cookie_applied:
            self._on_cookie_applied(self._cookie)
        self._reschedule_task()

    def clear(self) -> None:
        self.apply_manual_cookie("")

    def status_payload(self, *, uin: str = "") -> dict[str, Any]:
        if not self._cookie:
            renewal_status = "none"
        elif self._reauth_required:
            renewal_status = "reauth_required"
        elif not self._credential or not self._credential.has_renewal_material():
            renewal_status = "cookie_only"
        elif not self._auto_renew_enabled:
            renewal_status = "disabled"
        elif self._failures > 0:
            renewal_status = "retrying"
        else:
            renewal_status = "scheduled"

        expiry_ts = self._credential.expiry_timestamp() if self._credential else None
        return {
            "renewal_status": renewal_status,
            "auto_renew_enabled": self._auto_renew_enabled,
            "has_renewal_material": bool(self._credential and self._credential.has_renewal_material()),
            "uin": str(self._credential.musicid) if self._credential else str(uin or ""),
            "authorized_at": _iso_from_ts(self._authorized_at),
            "last_refresh_at": _iso_from_ts(self._last_refresh_at),
            "next_refresh_at": _iso_from_ts(self._next_refresh_at),
            "expires_at": _iso_from_ts(expiry_ts),
            "expired": bool(expiry_ts is not None and self._now() >= expiry_ts),
            "failures": self._failures,
            "last_error": self._last_error,
        }

    def _recompute_next_refresh(self) -> None:
        if (
            not self._auto_renew_enabled
            or not self._cookie
            or self._reauth_required
            or not self._credential
            or not self._credential.has_renewal_material()
        ):
            self._next_refresh_at = None
            return
        now = self._now()
        if self._failures > 0:
            idx = min(self._failures - 1, len(_RETRY_BACKOFF_SECONDS) - 1)
            self._next_refresh_at = now + _RETRY_BACKOFF_SECONDS[idx]
            return
        base = self._last_refresh_at or self._authorized_at or now
        target = base + _DAY_SECONDS
        exp = self._credential.expiry_timestamp()
        if exp is not None:
            target = min(target, exp - _MIN_REFRESH_LEAD_SECONDS)
        self._next_refresh_at = max(now + _MIN_SCHEDULE_SECONDS, target)

    def _persist(self) -> None:
        if self._on_persist:
            try:
                self._on_persist(self.export_state())
            except Exception as exc:
                logger.warning("QQ managed session persist failed: %s", type(exc).__name__)

    def start(self) -> None:
        self._recompute_next_refresh()
        self._reschedule_task()

    def stop(self) -> None:
        try:
            current_task = asyncio.current_task()
        except RuntimeError:
            current_task = None
        if self._task is not None:
            if self._task is not current_task:
                self._task.cancel()
            self._task = None

    def _reschedule_task(self) -> None:
        try:
            current_task = asyncio.current_task()
        except RuntimeError:
            current_task = None
        if self._task is not None:
            if self._task is not current_task:
                self._task.cancel()
            self._task = None
        if self._next_refresh_at is None:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        delay = max(1.0, self._next_refresh_at - self._now())
        self._task = loop.create_task(self._scheduled_runner(delay))

    async def _scheduled_runner(self, delay_seconds: float) -> None:
        try:
            await asyncio.sleep(delay_seconds)
            await self.refresh_now()
        except asyncio.CancelledError:
            return
        except Exception as exc:
            logger.warning("QQ scheduled refresh unexpected error: %s", type(exc).__name__)

    async def refresh_now(self) -> dict[str, Any]:
        async with self._lock:
            credential = self._credential
            if not credential or not credential.has_renewal_material():
                return {
                    "ok": False,
                    "result": "cookie_only",
                    "message": "当前为手动 Cookie 模式，无自动续期凭据；请重新扫码以启用自动续期",
                    "session": self.status_payload(),
                }
            status, next_cred = await self._client.refresh(credential)
            if self._credential is not credential:
                # An administrator replaced/cleared the session while the upstream
                # call was in flight. Discard this stale result instead of reviving
                # the old account's cookie over the newer one.
                return {
                    "ok": False,
                    "result": "superseded",
                    "message": "续期期间登录态已变更，本次续期结果已丢弃",
                    "session": self.status_payload(),
                }
            now = self._now()
            if status == "refreshed" and next_cred is not None:
                self._credential = next_cred
                self._cookie = next_cred.playback_cookie()
                self._reauth_required = False
                self._last_refresh_at = now
                self._last_error = ""
                self._failures = 0
                self._recompute_next_refresh()
                self._persist()
                if self._on_cookie_applied:
                    self._on_cookie_applied(self._cookie)
                self._reschedule_task()
                logger.info("QQ Music managed session refreshed successfully")
                return {
                    "ok": True,
                    "result": "refreshed",
                    "message": "QQ 音乐登录凭据已续期",
                    "session": self.status_payload(),
                }
            if status == "reauth_required":
                self._reauth_required = True
                self._last_error = "QQ 登录授权已失效，请重新扫码授权"
                self._failures = 0
                self._next_refresh_at = None
                self._persist()
                self._reschedule_task()
                logger.warning("QQ Music managed session requires re-authentication")
                return {
                    "ok": False,
                    "result": "reauth_required",
                    "message": self._last_error,
                    "session": self.status_payload(),
                }
            self._failures += 1
            self._last_error = (
                "QQ 接口触发频率限制，稍后自动重试"
                if status == "rate_limited"
                else "QQ 续期请求失败，稍后自动重试"
            )
            self._recompute_next_refresh()
            self._persist()
            self._reschedule_task()
            return {
                "ok": False,
                "result": status,
                "message": self._last_error,
                "session": self.status_payload(),
            }
