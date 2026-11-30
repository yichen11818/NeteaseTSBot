"""Issue #36: musicu.fcg 必须把会员票据放进请求体 comm，否则 VIP 歌曲返回 104003。"""
import json
import unittest
from unittest.mock import patch

import httpx

from backend.logger import logger
from backend.qqmusic import QQMusicClient


QQ_KEY_SECRET = "fixture-qqmusic-key"
WX_KEY_SECRET = "fixture-qm-keyst"


class QQMusicMembershipAuthTests(unittest.IsolatedAsyncioTestCase):
    def sent_comm(self, requests: list[dict]) -> dict:
        self.assertTrue(requests, "musicu.fcg 请求没有发出")
        return requests[-1]["comm"]

    def transport(self, requests: list[dict], payload: dict) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(json.loads(request.content.decode("utf-8")))
            return httpx.Response(200, json=payload)

        real_client = httpx.AsyncClient
        factory = lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs)
        self.enterContext(patch("backend.qqmusic.httpx.AsyncClient", side_effect=factory))

    async def test_qq_login_cookie_adds_authst_and_tme_login_type(self):
        client = QQMusicClient()
        client.set_cookie(f"uin=o12345; qqmusic_key={QQ_KEY_SECRET}")
        requests: list[dict] = []
        self.transport(requests, {"req_1": {"data": {"sip": [], "midurlinfo": []}}})

        await client.get_music_url("0027oMO61wWi55", "320")

        comm = self.sent_comm(requests)
        self.assertEqual(QQ_KEY_SECRET, comm["authst"])
        self.assertEqual(2, comm["tmeLoginType"])
        self.assertEqual("12345", comm["uin"])

    async def test_wechat_login_cookie_uses_login_type_one(self):
        client = QQMusicClient()
        client.set_cookie(f"wxuin=o067890; qm_keyst={WX_KEY_SECRET}")
        requests: list[dict] = []
        self.transport(requests, {"req_1": {"data": {"sip": [], "midurlinfo": []}}})

        await client.get_music_url("song-mid", "128")

        comm = self.sent_comm(requests)
        self.assertEqual(WX_KEY_SECRET, comm["authst"])
        self.assertEqual(1, comm["tmeLoginType"])

    async def test_anonymous_request_keeps_comm_free_of_membership_fields(self):
        client = QQMusicClient()
        client.set_cookie("uin=0")
        requests: list[dict] = []
        self.transport(requests, {"req_1": {"data": {"sip": [], "midurlinfo": []}}})

        await client.get_music_url("song-mid", "320")

        comm = self.sent_comm(requests)
        self.assertNotIn("authst", comm)
        self.assertNotIn("tmeLoginType", comm)

    async def test_vip_track_plays_once_membership_fields_are_sent(self):
        client = QQMusicClient()
        client.set_cookie(f"uin=12345; qqmusic_key={QQ_KEY_SECRET}")
        requests: list[dict] = []
        self.transport(requests, {"req_1": {"data": {
            "sip": ["https://audio.example.test/"],
            "midurlinfo": [{"purl": "M8000027oMO61wWi55.mp3?vkey=vip", "result": 0}],
        }}})

        self.assertEqual(
            "https://audio.example.test/M8000027oMO61wWi55.mp3?vkey=vip",
            await client.get_music_url_simple("0027oMO61wWi55", "320"),
        )
        self.assertEqual(QQ_KEY_SECRET, self.sent_comm(requests)["authst"])

    async def test_user_info_request_also_carries_membership_fields(self):
        client = QQMusicClient()
        client.set_cookie(f"uin=12345; qqmusic_key={QQ_KEY_SECRET}")
        requests: list[dict] = []
        self.transport(requests, {"code": 0})

        await client.get_user_info()

        comm = self.sent_comm(requests)
        self.assertEqual(QQ_KEY_SECRET, comm["authst"])
        self.assertEqual(2, comm["tmeLoginType"])
        self.assertEqual("12345", comm["uin"])

    async def test_membership_ticket_is_never_logged(self):
        client = QQMusicClient()
        with self.assertLogs(logger, level="DEBUG") as logs:
            client.set_cookie(f"uin=12345; qqmusic_key={QQ_KEY_SECRET}")
            requests: list[dict] = []
            self.transport(requests, {"req_1": {"data": {
                "sip": ["https://audio.example.test/"],
                "midurlinfo": [{"purl": "x.mp3?vkey=vip", "result": 0}],
            }}})
            await client.get_music_url_simple("song-mid", "320")
        output = "\n".join(logs.output)
        self.assertIn("membership_auth=True", output)
        self.assertNotIn(QQ_KEY_SECRET, output)

    async def test_missing_membership_ticket_is_reported_as_configuration_gap(self):
        client = QQMusicClient()
        client.set_cookie("uin=12345")
        self.transport([], {"req_1": {"data": {
            "sip": ["https://audio.example.test/"],
            "midurlinfo": [{"result": 104003}],
        }}})
        with self.assertLogs(logger, level="WARNING") as logs:
            self.assertIsNone(await client.get_music_url_simple("song-mid", "320"))
        output = "\n".join(logs.output)
        self.assertIn("result_code=104003", output)
        self.assertIn("qqmusic_key/qm_keyst", output)
