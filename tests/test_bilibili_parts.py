import unittest

from fastapi import HTTPException

from backend.bilibili_parts import (
    PartRef,
    part_metadata,
    part_ref,
    read_parts,
    requested_page,
)

BV = "BV1xx411c7mD"


class PartRefTests(unittest.TestCase):
    def test_key_and_url(self):
        reference = PartRef(BV, 2, 62132)
        self.assertEqual(f"{BV}~2~62132", reference.key)
        self.assertEqual(f"https://www.bilibili.com/video/{BV}?p=2", reference.url)

    def test_part_ref_accepts_reference(self):
        reference = part_ref(f"{BV}~3~62133")
        self.assertIsNotNone(reference)
        self.assertEqual((BV, 3, 62133), (reference.video, reference.page, reference.cid))

    def test_part_ref_accepts_av_reference(self):
        reference = part_ref("av1234~1~5678")
        self.assertEqual(("av1234", 1, 5678), (reference.video, reference.page, reference.cid))

    def test_part_ref_rejects_malformed_reference(self):
        for value in (f"{BV}~0~1", f"{BV}~1~0", f"{BV}~a~1", f"{BV}~1"):
            with self.subTest(value=value), self.assertRaises(HTTPException) as raised:
                part_ref(value)
            self.assertEqual(400, raised.exception.status_code)

    def test_part_ref_returns_none_for_plain_ids(self):
        self.assertIsNone(part_ref(BV))
        self.assertIsNone(part_ref(f"https://www.bilibili.com/video/{BV}?p=2"))


class RequestedPageTests(unittest.TestCase):
    def test_missing_page(self):
        self.assertIsNone(requested_page(BV))

    def test_parses_positive_page(self):
        self.assertEqual(2, requested_page(f"https://www.bilibili.com/video/{BV}?p=2"))

    def test_rejects_invalid_pages(self):
        for value in (f"{BV}?p=0", f"{BV}?p=abc", f"{BV}?p=1&p=2"):
            with self.subTest(value=value), self.assertRaises(HTTPException) as raised:
                requested_page(value)
            self.assertEqual(400, raised.exception.status_code)


class ReadPartsTests(unittest.TestCase):
    def _rows(self):
        return [
            {"page": 2, "cid": 22, "duration": 90, "part": "第二集"},
            {"page": 1, "cid": 11, "duration": 100, "part": "第一集"},
        ]

    def test_reads_and_sorts_pages(self):
        parts = read_parts(BV, self._rows())
        self.assertEqual([1, 2], [part.ref.page for part in parts])
        self.assertEqual([11, 22], [part.ref.cid for part in parts])
        self.assertEqual("第一集", parts[0].name)
        self.assertEqual(100000, parts[0].duration_ms)

    def test_rejects_empty_or_non_list(self):
        for rows in (None, [], "pages"):
            with self.subTest(rows=rows), self.assertRaises(HTTPException) as raised:
                read_parts(BV, rows)
            self.assertEqual(502, raised.exception.status_code)

    def test_rejects_invalid_rows(self):
        cases = [
            [{"page": 1, "cid": 0, "duration": 10}],
            [{"page": 1, "cid": 11, "duration": -1}],
            [{"page": "1", "cid": 11, "duration": 10}],
            "not-a-dict",
        ]
        for rows in cases:
            with self.subTest(rows=rows), self.assertRaises(HTTPException) as raised:
                read_parts(BV, rows if isinstance(rows, list) else [rows])
            self.assertEqual(502, raised.exception.status_code)

    def test_rejects_missing_or_duplicate_pages(self):
        with self.assertRaises(HTTPException) as raised:
            read_parts(BV, [{"page": 1, "cid": 11, "duration": 10}, {"page": 3, "cid": 33, "duration": 10}])
        self.assertEqual(502, raised.exception.status_code)

        with self.assertRaises(HTTPException) as raised:
            read_parts(BV, [{"page": 1, "cid": 11, "duration": 10}, {"page": 1, "cid": 12, "duration": 10}])
        self.assertEqual(502, raised.exception.status_code)

    def test_rejects_duplicate_cids(self):
        with self.assertRaises(HTTPException) as raised:
            read_parts(BV, [{"page": 1, "cid": 11, "duration": 10}, {"page": 2, "cid": 11, "duration": 10}])
        self.assertEqual(502, raised.exception.status_code)


class PartMetadataTests(unittest.TestCase):
    def test_part_metadata_rewrites_track_fields(self):
        parts = read_parts(
            BV,
            [
                {"page": 1, "cid": 11, "duration": 60, "part": "标题一"},
                {"page": 2, "cid": 22, "duration": 90, "part": "标题二"},
            ],
        )
        base = {
            "title": "视频",
            "artist": "UP",
            "album": "音乐",
            "duration_ms": 999,
            "artwork_url": "cover",
            "webpage_url": f"https://www.bilibili.com/video/{BV}",
        }
        metadata = part_metadata(base, parts[1])
        self.assertEqual(f"{BV}~2~22", metadata["part_key"])
        self.assertEqual(f"bilibili:{BV}~2~22", metadata["track_id"])
        self.assertEqual("视频 · P2 标题二", metadata["title"])
        self.assertEqual(90000, metadata["duration_ms"])
        self.assertEqual(f"https://www.bilibili.com/video/{BV}?p=2", metadata["webpage_url"])
        self.assertEqual("UP", metadata["artist"])


if __name__ == "__main__":
    unittest.main()
