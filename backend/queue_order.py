from fastapi import HTTPException
from pydantic import BaseModel, StrictInt
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from .models import QueueItem


class QueueOrderRequest(BaseModel):
    track_ids: list[StrictInt]


queue_rank = func.coalesce(QueueItem.sort_rank, QueueItem.id)


def item_rank(session: Session, item_id: int) -> int | None:
    return session.scalar(select(queue_rank).where(QueueItem.id == item_id))


def persist_queue_order(session: Session, ids: list[int]) -> None:
    if len(ids) != len(set(ids)):
        raise HTTPException(400, "队列排序中有重复条目")
    session.execute(text("BEGIN IMMEDIATE"))
    if set(ids) != set(session.scalars(select(QueueItem.id))):
        session.rollback()
        raise HTTPException(409, "队列条目已变更，请刷新后重排")
    if ids:
        session.execute(update(QueueItem), [
            {"id": item_id, "sort_rank": rank}
            for rank, item_id in enumerate(ids, start=-len(ids))
        ])
    session.commit()
