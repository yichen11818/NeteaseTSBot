import unittest
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException

from backend import main
from backend.bilibili_collections import CollectionItem, CollectionPreview


def preview(kind="season", title="样片日记", count=3):
    return CollectionPreview(
        kind=kind,
        id=2046621,
        mid=946974,
        title=title,
        total=count,
        items=[
            CollectionItem(bvid=f"BV1xx411c7m{i}", title=f"第{i}集", duration_ms=60000)
            for i in range(1, count + 1)
        ],
    )


class BilibiliCollectionChatTests(unittest.IsolatedAsyncioTestCase):
    async def call(self, cmd, arg, *, fetch=None, insert=None, play=None):
        reply = AsyncMock()
        with patch.object(main, "fetch_collection", fetch or (lambda *a, **k: preview())), patch.object(
            main, "_insert_bilibili_collection_rows", insert or (lambda p: ([11, 12, 13], 0))
        ), patch.object(
            main, "_get_admin_bilibili_cookie_or_none", return_value=None
        ), patch.object(
            main, "_start_chat_bilibili_playback", play or AsyncMock()
        ) as playback:
            await main._handle_bilibili_collection_chat(cmd, arg, reply)
        return reply, playback

    async def test_empty_argument_shows_usage(self):
        reply, _ = await self.call("bilibili_season", "   ")
        message = reply.await_args.args[0]
        self.assertIn("用法", message)

    async def test_collection_link_queues_every_episode(self):
        reply, playback = await self.call(
            "bilibili_season",
            "https://space.bilibili.com/946974/channel/collectiondetail?sid=2046621",
        )
        self.assertIn("合集", reply.await_args.args[0])
        self.assertIn("3 个视频", reply.await_args.args[0])
        playback.assert_awaited_once_with(11)

    async def test_favourite_media_id(self):
        reply, _ = await self.call("bilibili_fav", "3600132992", fetch=lambda *a, **k: preview("fav", "翻译过的歌~"))
        message = reply.await_args.args[0]
        self.assertIn("收藏夹", message)
        self.assertIn("翻译过的歌~", message)

    async def test_unknown_input_is_rejected(self):
        reply, _ = await self.call("bilibili_fav", "随便写点东西")
        self.assertIn("没有识别出", reply.await_args.args[0])

    async def test_video_link_without_season_is_rejected(self):
        with patch.object(main, "_fetch_bilibili_view_sync", return_value={"bvid": "BV1xx411c7mD"}):
            reply, _ = await self.call("bilibili_season", "BV1xx411c7mD")
        self.assertIn("没有识别出", reply.await_args.args[0])

    async def test_lookup_failure_is_reported(self):
        def boom(*args, **kwargs):
            raise HTTPException(status_code=502, detail="blocked")

        reply, _ = await self.call("bilibili_season", "https://space.bilibili.com/1/channel/collectiondetail?sid=2", fetch=boom)
        self.assertIn("失败", reply.await_args.args[0])

    async def test_multi_page_video_queues_every_page(self):
        view = {
            "bvid": "BV1xx411c7mD",
            "title": "173 集歌回",
            "pages": [{"page": i, "cid": 100 + i, "duration": 240, "part": f"第{i}集"} for i in range(1, 4)],
        }
        reply = AsyncMock()
        with patch.object(main, "_fetch_bilibili_view_sync", return_value=view), patch.object(
            main, "_enqueue_bilibili_pages", AsyncMock(return_value={"ok": True, "count": 3, "id": 7})
        ) as enqueue, patch.object(main, "fetch_collection") as fetch, patch.object(
            main, "_start_chat_bilibili_playback", AsyncMock()
        ) as playback:
            await main._handle_bilibili_collection_chat("bilibili_season", "BV1xx411c7mD", reply)
        enqueue.assert_awaited_once()
        playback.assert_awaited_once_with(7)
        self.assertIn("3 个分P", reply.await_args.args[0])
        fetch.assert_not_called()

    async def test_skipped_videos_are_reported(self):
        reply, _ = await self.call(
            "bilibili_season",
            "https://space.bilibili.com/946974/channel/collectiondetail?sid=2046621",
            insert=lambda p: ([11, 12], 1),
        )
        message = reply.await_args.args[0]
        self.assertIn("2 个视频", message)
        self.assertIn("跳过 1 个", message)


if __name__ == "__main__":
    unittest.main()
