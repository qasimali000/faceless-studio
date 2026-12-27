"""Approving a week of videos in one sitting."""

from __future__ import annotations

import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..domain.errors import StudioError
from ..domain.models import Channel, Post, Video
from ..domain.schedule import next_free_slot
from . import services


def waiting(s: Session) -> list[tuple[Video, Channel]]:
    """Finished videos, in the order they would be posted."""
    rows = select(Video).where(Video.status == "review", Video.output_path != "").order_by(Video.channel_id, Video.id)
    return [(v, v.channel) for v in s.scalars(rows) if not v.channel.archived]


def free_slots(s: Session, channel: Channel, count: int) -> list[float]:
    taken = select(Post.scheduled_at).where(Post.channel_id == channel.id, Post.status != "cancelled")
    busy, out = set(s.scalars(taken)), []
    while len(out) < count:
        at = next_free_slot(channel.slot_days, channel.slot_times, channel.timezone, busy, time.time())
        if at is None:
            break
        busy.add(at)
        out.append(at)
    return out


def approve(s: Session, ids: list[int]) -> list[dict]:
    """Approve and schedule each one. A video that cannot go out leaves the others alone."""
    results = []
    for id_ in dict.fromkeys(ids):
        video = services.need(s, Video, id_)
        title = video.title
        try:
            with s.begin_nested():
                services.approve(s, video)
                post = services.schedule(s, video, services.need(s, Channel, video.channel_id))
            results.append({"id": id_, "title": title, "at": post.scheduled_at, "error": ""})
        except StudioError as e:
            s.refresh(video)
            results.append({"id": id_, "title": title, "at": None, "error": str(e)})
    return results
