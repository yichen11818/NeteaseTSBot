import unittest

from backend import bilibili_proto


def _varint(value: int) -> bytes:
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def _tag(field: int, wire_type: int) -> bytes:
    return _varint((field << 3) | wire_type)


def _message(field: int, payload: bytes) -> bytes:
    return _tag(field, 2) + _varint(len(payload)) + payload


def _text(field: int, value: str) -> bytes:
    return _message(field, value.encode("utf-8"))


def _number(field: int, value: int) -> bytes:
    return _tag(field, 0) + _varint(value)


def _track(track_id: int, lan: str, lan_doc: str, url: str) -> bytes:
    return (
        _number(1, track_id)
        + _text(2, f"{lan}-{track_id}")
        + _text(3, lan)
        + _text(4, lan_doc)
        + _text(5, url)
    )


class BilibiliProtoTests(unittest.TestCase):
    def test_parses_subtitle_tracks(self):
        payload = _message(
            1,
            _message(3, _track(11, "ai-zh", "中文（AI）", "//aisubtitle.hdslb.com/a.json"))
            + _message(3, _track(12, "ai-en", "English (AI)", "//aisubtitle.hdslb.com/b.json")),
        )
        tracks = bilibili_proto.parse_web_subtitle_response(payload)
        self.assertEqual(2, len(tracks))
        self.assertEqual("ai-zh", tracks[0]["lan"])
        self.assertEqual("中文（AI）", tracks[0]["lan_doc"])
        self.assertEqual("//aisubtitle.hdslb.com/a.json", tracks[0]["subtitle_url"])
        self.assertEqual(11, tracks[0]["id"])
        self.assertEqual("ai-zh-11", tracks[0]["id_str"])
        self.assertEqual("ai-en", tracks[1]["lan"])

    def test_skips_tracks_without_url_or_language(self):
        payload = _message(
            1,
            _message(3, _number(1, 1) + _text(3, "ai-zh"))
            + _message(3, _text(5, "//aisubtitle.hdslb.com/c.json")),
        )
        self.assertEqual([], bilibili_proto.parse_web_subtitle_response(payload))

    def test_empty_and_malformed_payloads_return_empty(self):
        self.assertEqual([], bilibili_proto.parse_web_subtitle_response(b""))
        self.assertEqual([], bilibili_proto.parse_web_subtitle_response(b"\xff\xff\xff"))
        self.assertEqual([], bilibili_proto.parse_web_subtitle_response(b"{}"))

    def test_unknown_fields_are_skipped(self):
        payload = _message(
            1,
            _number(9, 5)
            + _message(
                3,
                _track(9, "ai-zh", "中文", "//x/y.json") + _number(9, 5) + _text(10, "extra"),
            )
            + _text(11, "trailing"),
        )
        tracks = bilibili_proto.parse_web_subtitle_response(payload)
        self.assertEqual(1, len(tracks))
        self.assertEqual("ai-zh", tracks[0]["lan"])

    def test_truncated_message_returns_empty(self):
        payload = _message(1, _message(3, _track(1, "ai-zh", "中文", "//x/y.json")))
        self.assertEqual([], bilibili_proto.parse_web_subtitle_response(payload[:-3]))


if __name__ == "__main__":
    unittest.main()
