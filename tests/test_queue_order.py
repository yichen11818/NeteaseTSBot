import unittest
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend import db, main
from backend.models import QueueItem
from backend.queue_order import QueueOrderRequest, persist_queue_order, queue_rank


def track(title):
    return QueueItem(track_id=title, title=title, source_url=title)


class QueueOrderTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.engine = create_engine('sqlite://')
        self.addCleanup(self.engine.dispose)
        db.Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine)
        with self.sessions.begin() as session:
            session.add_all([track('first'), track('second'), track('third')])

    async def test_order_survives_new_session_and_appends_at_tail(self):
        with self.sessions() as session, patch.object(main, '_schedule_ts_description_update'):
            main.reorder_queue(QueueOrderRequest(track_ids=[3, 1, 2]), session)
        with self.sessions.begin() as session:
            session.add(track('fourth'))
        with self.sessions() as session:
            self.assertEqual([(3, 'third'), (1, 'first'), (2, 'second'), (4, 'fourth')],
                             [(row['id'], row['title']) for row in main.get_queue(session)])

    def test_invalid_permutation_leaves_existing_order_intact(self):
        with self.sessions() as session:
            persist_queue_order(session, [2, 3, 1])
            for ids, status in [([2, 2, 1], 400), ([1, 2], 409), ([1, 2, 4], 409)]:
                with self.assertRaises(HTTPException) as error:
                    persist_queue_order(session, ids)
                self.assertEqual(status, error.exception.status_code)
            self.assertEqual([2, 3, 1], list(session.scalars(select(QueueItem.id).order_by(queue_rank))))

    def test_legacy_table_upgrade_is_idempotent_and_preserves_rows(self):
        with self.engine.begin() as connection:
            connection.exec_driver_sql('ALTER TABLE queue_items DROP COLUMN sort_rank')
        with patch.object(db, '_engine', self.engine):
            db.create_db_and_tables()
            db.create_db_and_tables()
        with self.sessions() as session:
            self.assertEqual([1, 2, 3], [row['id'] for row in main.get_queue(session)])
