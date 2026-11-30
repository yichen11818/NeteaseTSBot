import unittest
from unittest.mock import patch

from backend import bilibili_wbi as wbi

IMG_KEY = "7cd084941338484aae1ad9425b84077c"
SUB_KEY = "4932caff0ff746eab6f01bf08b70ac45"


class WbiSignTests(unittest.TestCase):
    def setUp(self):
        wbi.clear_wbi_key_cache()

    def test_mixin_key_uses_position_table_and_is_32_chars(self):
        key = wbi.mixin_key(IMG_KEY, SUB_KEY)
        raw = IMG_KEY + SUB_KEY
        expected = "".join(raw[i] for i in wbi._MIXIN_KEY_ENC_TAB)[:32]
        self.assertEqual(32, len(key))
        self.assertEqual(expected, key)
        self.assertEqual(key, wbi.mixin_key(IMG_KEY, SUB_KEY))

    def test_mixin_key_rejects_short_keys(self):
        with self.assertRaises(ValueError):
            wbi.mixin_key("short", "keys")

    def test_sign_params_adds_wts_and_w_rid(self):
        keys = wbi.WbiKeys(IMG_KEY, SUB_KEY)
        signed = wbi.sign_params({"bvid": "BV1xx411c7mD", "cid": 123}, keys, timestamp=1700000000)
        self.assertEqual(1700000000, signed["wts"])
        self.assertEqual("BV1xx411c7mD", signed["bvid"])
        self.assertEqual(32, len(str(signed["w_rid"])))
        int(str(signed["w_rid"]), 16)

    def test_sign_params_is_deterministic_for_same_timestamp(self):
        keys = wbi.WbiKeys(IMG_KEY, SUB_KEY)
        first = wbi.sign_params({"bvid": "BV1", "cid": 1}, keys, timestamp=1700000000)
        second = wbi.sign_params({"cid": 1, "bvid": "BV1"}, keys, timestamp=1700000000)
        self.assertEqual(first, second)
        third = wbi.sign_params({"bvid": "BV1", "cid": 1}, keys, timestamp=1700000001)
        self.assertNotEqual(first["w_rid"], third["w_rid"])

    def test_sign_params_strips_forbidden_characters(self):
        keys = wbi.WbiKeys(IMG_KEY, SUB_KEY)
        signed = wbi.sign_params({"keyword": "a!b'c(d)e*f"}, keys, timestamp=1700000000)
        self.assertEqual("abcdef", signed["keyword"])

    def test_sign_params_does_not_reuse_incoming_signature(self):
        keys = wbi.WbiKeys(IMG_KEY, SUB_KEY)
        signed = wbi.sign_params(
            {"bvid": "BV1", "w_rid": "old", "wts": 1}, keys, timestamp=1700000000
        )
        self.assertEqual(1700000000, signed["wts"])
        self.assertEqual(32, len(str(signed["w_rid"])))
        self.assertNotEqual("old", signed["w_rid"])

    def test_remember_wbi_keys_extracts_filenames(self):
        keys = wbi.remember_wbi_keys(
            f"https://i0.hdslb.com/bfs/wbi/{IMG_KEY}.png",
            f"https://i0.hdslb.com/bfs/wbi/{SUB_KEY}.png",
        )
        self.assertIsNotNone(keys)
        self.assertEqual((IMG_KEY, SUB_KEY), (keys.img_key, keys.sub_key))
        self.assertIsNone(wbi.remember_wbi_keys("", ""))

    def test_get_wbi_keys_caches_within_ttl(self):
        calls = []

        class FakeResponse:
            headers = {"content-type": "application/json; charset=utf-8"}

            def raise_for_status(self):
                pass

            def json(self):
                return {
                    "code": -101,
                    "data": {
                        "wbi_img": {
                            "img_url": f"https://i0.hdslb.com/bfs/wbi/{IMG_KEY}.png",
                            "sub_url": f"https://i0.hdslb.com/bfs/wbi/{SUB_KEY}.png",
                        }
                    },
                }

        class FakeClient:
            def __init__(self, **kwargs):
                calls.append(kwargs)

            def __enter__(self):
                return self

            def __exit__(self, *exc_info):
                return False

            def get(self, url):
                return FakeResponse()

        with patch.object(wbi.httpx, "Client", FakeClient):
            first = wbi.get_wbi_keys()
            second = wbi.get_wbi_keys()
            forced = wbi.get_wbi_keys(force=True)

        self.assertEqual(IMG_KEY, first.img_key)
        self.assertEqual(first, second)
        self.assertEqual(first, forced)
        self.assertEqual(2, len(calls))

    def test_get_wbi_keys_rejects_payload_without_wbi_img(self):
        class FakeResponse:
            headers = {"content-type": "application/json; charset=utf-8"}

            def raise_for_status(self):
                pass

            def json(self):
                return {"code": 0, "data": {}}

        class FakeClient:
            def __init__(self, **kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *exc_info):
                return False

            def get(self, url):
                return FakeResponse()

        with patch.object(wbi.httpx, "Client", FakeClient), self.assertRaises(ValueError):
            wbi.get_wbi_keys()

    def test_non_json_response_reports_readable_error(self):
        class FakeResponse:
            status_code = 403
            headers = {"content-type": "text/html; charset=utf-8"}

            def raise_for_status(self):
                pass

            def json(self):
                raise ValueError("Expecting value: line 1 column 1 (char 0)")

        class FakeClient:
            def __init__(self, **kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *exc_info):
                return False

            def get(self, url):
                return FakeResponse()

        with patch.object(wbi.httpx, "Client", FakeClient), self.assertRaises(ValueError) as raised:
            wbi.get_wbi_keys()
        self.assertIn("non-json", str(raised.exception))
        self.assertIn("403", str(raised.exception))

    def test_failed_key_fetch_is_cached_for_a_minute(self):
        calls = []

        class FailingClient:
            def __init__(self, **kwargs):
                calls.append(kwargs)

            def __enter__(self):
                return self

            def __exit__(self, *exc_info):
                return False

            def get(self, url):
                raise wbi.httpx.ConnectError("blocked")

        with patch.object(wbi.httpx, "Client", FailingClient):
            with self.assertRaises(Exception):
                wbi.get_wbi_keys()
            with self.assertRaises(Exception):
                wbi.get_wbi_keys()
            self.assertEqual(1, len(calls), "second call must reuse the cached failure")
            with self.assertRaises(Exception):
                wbi.get_wbi_keys(force=True)
            self.assertEqual(2, len(calls), "force bypasses the failure cache")


if __name__ == "__main__":
    unittest.main()
