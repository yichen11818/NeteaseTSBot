import unittest
import asyncio
from contextlib import ExitStack
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend import main
from backend.db import Base
from backend.models import QueueItem


LINK = 'https://y.qq.com/n/ryqq_v2/playlist/123?ADTAG=h5_share_playlist'
SONGS = [
    {'songmid': 'FirstMID', 'songname': 'First song', 'interval': 138,
     'singer': [{'name': 'Artist'}], 'albummid': 'AlbumMID'},
    {'mid': 'SecondMID', 'name': 'Second song', 'interval': 192},
]


class QQPlaylistImportTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        engine = create_engine('sqlite:///:memory:')
        Base.metadata.create_all(engine)
        self.addCleanup(engine.dispose)
        self.sessions = sessionmaker(bind=engine)
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        for name, value in {
            'new_session': self.sessions,
            '_get_admin_qqmusic_cookie': lambda session: 'uin=12345; qqmusic_key=fixture',
            '_auto_start_if_idle': AsyncMock(return_value=False),
            '_schedule_ts_description_update': lambda: None,
        }.items():
            self.stack.enter_context(patch.object(main, name, value))
        self.stack.enter_context(patch.object(main, 'qqmusic', type(main.qqmusic)()))
        self.upstream = self.stack.enter_context(patch.object(main.qqmusic, '_get', AsyncMock(
            return_value={'code': 0, 'cdlist': [{'dissname': 'Test playlist', 'songlist': SONGS}]})))
        self.stream = self.stack.enter_context(patch.object(main.qqmusic, 'get_music_url_simple', AsyncMock(
            return_value='https://audio.example.test/track')))
        self.notice = self.stack.enter_context(patch.object(main.voice, 'send_notice', AsyncMock()))
        self.start_track = self.stack.enter_context(patch.object(main, '_start_resolved_queue_item', AsyncMock()))
        self.stack.enter_context(patch.multiple(main, _playback_lock=asyncio.Lock(), _play_request_generation=0,
            _pending_play_request_generation=None, _pending_queue_item_id=None, _auto_play_retry_task=None,
            _recovery_state=None, _deferred_queue_item_ids=set(), _repeat_mode='none', _shuffle_enabled=False))

    def queued(self):
        with self.sessions() as session:
            return [(item.track_id, item.title, item.duration) for item in session.scalars(select(QueueItem).order_by(QueueItem.id))]

    async def web_import(self, play_now=False):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url='http://test') as client:
            return await client.post('/resolve/share', json={'text': LINK, 'enqueue': True, 'play_now': play_now})

    async def test_chat_playlist_link_adds_both_songs_in_order(self):
        await main._handle_chat_command('Listener', f'playlist {LINK}')
        self.assertIn('加入 2 首', self.notice.await_args.args[0])
        self.assertEqual([('qqmusic:FirstMID', 'First song', 138000), ('qqmusic:SecondMID', 'Second song', 192000)], self.queued())
        self.start_track.assert_not_awaited()
        self.stream.assert_not_awaited()

    async def test_web_share_import_starts_only_first_song(self):
        response = await self.web_import(play_now=True)
        self.assertEqual(200, response.status_code)
        body = response.json()
        self.assertEqual(('Test playlist', True, 2, 0, ''), (body['title'], body['enqueued'], body['added'], body['failed'], body['playback_error']))
        self.assertEqual([('qqmusic:FirstMID', 'First song', 138000), ('qqmusic:SecondMID', 'Second song', 192000)], self.queued())
        self.start_track.assert_awaited_once()
        self.assertEqual('FirstMID', self.stream.await_args.args[0])
        self.assertEqual(1, self.stream.await_count)

    async def test_unplayable_first_song_does_not_discard_imported_tracks(self):
        self.stream.return_value = None
        response = await self.web_import(play_now=True)
        self.assertEqual(200, response.status_code)
        self.assertEqual(2, response.json()['added'])
        self.assertTrue(response.json()['playback_error'])
        self.assertEqual(2, len(self.queued()))
        self.start_track.assert_not_awaited()

    async def test_upstream_error_cannot_be_reported_as_a_successful_empty_import(self):
        self.upstream.return_value = {'code': -1, 'cdlist': []}
        response = await self.web_import()
        self.assertEqual(502, response.status_code)
        self.assertEqual([], self.queued())
        self.stream.assert_not_awaited()

    async def test_play_stops_import_when_superseded(self):
        self.start_track.side_effect = HTTPException(409, 'superseded')
        response = await self.web_import(play_now=True)
        self.assertEqual(409, response.status_code)
        self.assertEqual(1, self.stream.await_count)
