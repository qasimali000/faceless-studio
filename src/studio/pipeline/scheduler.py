"""Periodic planning. Safe to run in several processes: every action is deduplicated by the queue."""

from __future__ import annotations

import time

from sqlalchemy import func, select

from ..domain.models import Channel, Connection, Idea, Job, Post, Video
from ..domain.schedule import slots_between
from ..infra import queue
from ..infra.db import log, write
from ..infra.settings import get_settings
from . import alerts, services
from .handlers import on_final_failure

HORIZON = 3 * 86400
METRICS_EVERY = 6 * 3600
IDEAS_EVERY = 12 * 3600


def tick(now: float | None = None) -> None:
    now = now or time.time()
    for job in queue.reap():
        on_final_failure(job.kind, job.payload, job.error)
    release_due_posts(now)
    run_autopilot(now)
    queue_metrics(now)
    alerts.plan(now)


def release_due_posts(now: float) -> None:
    grace = get_settings().late_grace_hours * 3600
    with write() as s:
        for post in s.scalars(select(Post).where(Post.status == "scheduled", Post.scheduled_at <= now)):
            if post.scheduled_at < now - grace:
                active = select(Job.id).where(
                    Job.dedupe == f"post.publish:{post.id}", Job.status.in_(("queued", "running"))
                )
                if s.scalar(active):
                    continue
                post.status = "missed"
                post.error = "The studio was not running at the scheduled time."
                log(s, "post", post.id, f"Missed '{post.video.title}' on {post.channel.name}", "error")
            else:
                queue.enqueue(s, "post.publish", str(post.id), {"post_id": post.id}, max_attempts=6)


def run_autopilot(now: float) -> None:
    with write() as s:
        channels = s.scalars(
            select(Channel).where(Channel.autopilot.is_(True), Channel.archived.is_(False), Channel.kind == "narrated")
        ).all()
        for channel in channels:
            _fill(s, channel, now)


def _fill(s, channel: Channel, now: float) -> None:
    mine = select(func.count(Video.id)).where(Video.channel_id == channel.id)
    if s.scalar(mine.where(Video.status == "failed", Video.updated_at > now - 86400)) >= 3:
        channel.autopilot = False
        log(s, "channel", channel.id, f"Autopilot paused on {channel.name}: 3 failures in a day", "error")
        return
    slots = slots_between(channel.slot_days, channel.slot_times, channel.timezone, now, now + HORIZON)
    booked = set(
        s.scalars(
            select(Post.scheduled_at).where(Post.channel_id == channel.id, Post.scheduled_at > now,
                                            Post.status != "cancelled")
        )
    )  # fmt: skip
    # Videos on their way that do not have a place on the calendar yet.
    posted = select(Post.video_id).where(Post.channel_id == channel.id, Post.status != "cancelled")
    coming = s.scalar(
        mine.where(
            Video.status.in_(("scripting", "script_review", "producing", "review", "approved")),
            Video.id.not_in(posted),
        )
    )
    gap = sum(1 for x in slots if x not in booked) - coming
    if gap <= 0:
        return
    usable = ("approved", "new") if channel.auto_approve else ("approved",)
    ideas = select(Idea).where(Idea.channel_id == channel.id, Idea.status.in_(usable))
    for idea in s.scalars(ideas.order_by(Idea.status, Idea.score.desc()).limit(gap)):
        services.start_video(s, idea)
        gap -= 1
    waiting = s.scalar(select(func.count(Idea.id)).where(Idea.channel_id == channel.id, Idea.status == "new"))
    recent = s.scalar(
        select(Job.id).where(Job.dedupe == f"ideas.generate:{channel.id}", Job.created_at > now - IDEAS_EVERY)
    )
    if gap > 0 and not waiting and not recent:
        services.start_ideas(s, channel, 10)


def queue_metrics(now: float) -> None:
    with write() as s:
        for connection_id in s.scalars(select(Connection.id).where(Connection.status == "ok")).all():
            key = f"metrics.sync:{connection_id}"
            if not s.scalar(select(Job.id).where(Job.dedupe == key, Job.created_at > now - METRICS_EVERY)):
                queue.enqueue(s, "metrics.sync", str(connection_id), {"connection_id": connection_id})
