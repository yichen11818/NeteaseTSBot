import unittest
from unittest.mock import patch

import httpx

from backend import main


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


def _client_factory(payload=None, error=None):
    class FakeClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc_info):
            return False

        def get(self, url):
            if error is not None:
                raise error
            return _FakeResponse(payload)

    return FakeClient


class BilibiliCookieCheckTests(unittest.TestCase):
    def setUp(self):
        main._bilibili_cookie_probe_cache.clear()

    def test_empty_cookie_is_not_probed(self):
        with patch.object(main, "_request_bilibili_cookie_probe") as probe:
            result = main._probe_bilibili_cookie_status("  ")
        probe.assert_not_called()
        self.assertFalse(result["valid"])
        self.assertEqual("cookie_empty", result["reason"])

    def test_probe_is_cached_and_force_bypasses_cache(self):
        payload = {"valid": True, "mid": 1, "reason": "", "checked_at": 1}
        with patch.object(main, "_request_bilibili_cookie_probe", return_value=dict(payload)) as probe:
            first = main._probe_bilibili_cookie_status("SESSDATA=a")
            second = main._probe_bilibili_cookie_status("SESSDATA=a")
            forced = main._probe_bilibili_cookie_status("SESSDATA=a", force=True)
        self.assertEqual(2, probe.call_count)
        self.assertEqual(first, second)
        self.assertEqual(first, forced)

    def test_logged_in_nav_payload_maps_to_valid_status(self):
        payload = {
            "code": 0,
            "data": {
                "isLogin": True,
                "mid": 42,
                "uname": "Tester",
                "level_info": {"current_level": 5},
                "vipStatus": 1,
                "vipDueDate": 1800000000000,
            },
        }
        with patch.object(main.httpx, "Client", _client_factory(payload)):
            result = main._request_bilibili_cookie_probe("SESSDATA=a")
        self.assertTrue(result["valid"])
        self.assertEqual(42, result["mid"])
        self.assertEqual("Tester", result["uname"])
        self.assertEqual(5, result["level"])
        self.assertEqual(1, result["vip_status"])
        self.assertEqual("", result["reason"])

    def test_logged_out_nav_payload_reports_reason(self):
        payload = {"code": -101, "data": {"isLogin": False}}
        with patch.object(main.httpx, "Client", _client_factory(payload)):
            result = main._request_bilibili_cookie_probe("SESSDATA=expired")
        self.assertFalse(result["valid"])
        self.assertEqual("not_logged_in", result["reason"])

    def test_network_failure_is_reported_not_raised(self):
        with patch.object(
            main.httpx, "Client", _client_factory(error=httpx.ConnectError("boom"))
        ):
            result = main._request_bilibili_cookie_probe("SESSDATA=a")
        self.assertFalse(result["valid"])
        self.assertEqual("network_error", result["reason"])


if __name__ == "__main__":
    unittest.main()
