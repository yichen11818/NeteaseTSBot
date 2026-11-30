import unittest
from unittest.mock import patch

from fastapi import HTTPException

from backend import main


class BilibiliSearchTests(unittest.IsolatedAsyncioTestCase):
    async def test_wbi_search_endpoint_is_preferred(self):
        payload = {"result": [], "numResults": 7, "numPages": 2}
        with patch.object(main, "_request_bilibili_api_sync", return_value=payload) as request:
            result = await main._bilibili_search_videos(keywords="周杰伦", limit=5, page=1)
        self.assertEqual(1, request.call_count)
        self.assertEqual("/x/web-interface/wbi/search/type", request.call_args.args[0])
        self.assertTrue(request.call_args.kwargs["sign"])
        self.assertEqual("https://search.bilibili.com/", request.call_args.kwargs["referer"])
        self.assertEqual(7, result["total"])
        self.assertTrue(result["has_more"])

    async def test_legacy_endpoint_is_used_when_wbi_fails(self):
        payload = {"result": [], "numResults": 0, "numPages": 0}

        def side_effect(path, params, **kwargs):
            if "wbi" in path:
                raise HTTPException(status_code=502, detail="wbi blocked")
            return payload

        with patch.object(main, "_request_bilibili_api_sync", side_effect=side_effect) as request:
            result = await main._bilibili_search_videos(keywords="test")
        self.assertEqual(2, request.call_count)
        self.assertEqual("/x/web-interface/search/type", request.call_args.args[0])
        self.assertFalse(request.call_args.kwargs["sign"])
        self.assertFalse(result["has_more"])

    async def test_risk_control_payload_falls_back_to_legacy(self):
        def side_effect(path, params, **kwargs):
            if "wbi" in path:
                # code=0 with only v_voucher and no result list
                return {"v_voucher": "risk-challenge"}
            return {"result": [], "numResults": 1, "numPages": 1}

        with patch.object(main, "_request_bilibili_api_sync", side_effect=side_effect) as request:
            result = await main._bilibili_search_videos(keywords="test")
        self.assertEqual(2, request.call_count)
        self.assertEqual("/x/web-interface/search/type", request.call_args.args[0])
        self.assertEqual(1, result["total"])

    async def test_both_endpoints_failing_returns_502(self):
        with patch.object(
            main, "_request_bilibili_api_sync", side_effect=RuntimeError("network down")
        ):
            with self.assertRaises(HTTPException) as raised:
                await main._bilibili_search_videos(keywords="test")
        self.assertEqual(502, raised.exception.status_code)

    async def test_search_params_are_passed_through(self):
        payload = {"result": [], "numResults": 0, "numPages": 0}
        with patch.object(main, "_request_bilibili_api_sync", return_value=payload) as request:
            await main._bilibili_search_videos(keywords=" 测试 ", limit=999, page=0)
        params = request.call_args.args[1]
        self.assertEqual("测试", params["keyword"])
        self.assertEqual("测试", params["Search_key"])
        self.assertEqual("video", params["search_type"])
        self.assertEqual(1, params["page"])
        self.assertEqual(50, params["page_size"])

    async def test_empty_keywords_rejected(self):
        with self.assertRaises(HTTPException) as raised:
            await main._bilibili_search_videos(keywords="   ")
        self.assertEqual(400, raised.exception.status_code)


if __name__ == "__main__":
    unittest.main()
