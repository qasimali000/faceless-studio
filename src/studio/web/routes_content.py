"""Ideas, videos, posts and the overview."""

from __future__ import annotations

import time

from fastapi import APIRouter
from sqlalchemy import func, select

from ..domain.errors import StudioError
from ..domain.models import Channel, Event, Idea, Job, Post, Source, Video
from ..domain.states import move
from ..infra.db import log, read, write
from ..infra.queue import enqueue
from ..pipeline import review, services
from ..providers import visuals
from .schemas import (
    GenerateIn,
    IdeaIn,
    IdeaPatch,
    MakeIn,
    RedoIn,
    RescheduleIn,
    ScheduleIn,
    VideoPatch,
)

router = APIRouter(prefix="/api")


def video_dict(v: Video, full: bool = False) -> dict:
    out = v.to_dict("output_path", "thumb_path", *(() if full else ("script", "description")))
    return {**out, "has_file": bool(v.output_path), "stamp": int(v.updated_at)}


def post_dict(p: Post) -> dict:
    return {**p.to_dict("resume"), "title": p.video.title, "stamp": int(p.video.updated_at)}


@router.get("/overview")
def overview():
    now = time.time()
    with read() as s:
        active = Channel.archived.is_(False)
        attention = s.scalars(
            select(Video)
            .where(Video.status.in_(("review", "script_review", "failed")))
            .order_by(Video.updated_at.desc())
            .limit(30)
        )
        problems = s.scalars(
            select(Post).where(Post.status.in_(("failed", "missed"))).order_by(Post.scheduled_at.desc()).limit(20)
        )
        coming = s.scalars(
            select(Post).where(Post.status.in_(("scheduled", "publishing"))).order_by(Post.scheduled_at).limit(12)
        )
        recent = s.scalars(select(Post).where(Post.status == "published").order_by(Post.published_at.desc()).limit(8))
        working = s.scalars(select(Video).where(Video.status.in_(("scripting", "producing"))))
        week = select(func.count(Post.id)).where(Post.status == "published", Post.published_at > now - 7 * 86400)
        return {
            "attention": [video_dict(v) for v in attention],
            "problems": [post_dict(p) for p in problems],
            "upcoming": [post_dict(p) for p in coming],
            "recent": [post_dict(p) for p in recent],
            "working": [video_dict(v) for v in working],
            "counts": {
                "channels": s.scalar(select(func.count(Channel.id)).where(active)),
                "scheduled": s.scalar(select(func.count(Post.id)).where(Post.status == "scheduled")),
                "posted_week": s.scalar(week.where(Post.mode == "live")),
                "sandbox_week": s.scalar(week.where(Post.mode == "sandbox")),
            },
        }


@router.get("/ideas")
def ideas():
    with read() as s:
        rows = s.scalars(
            select(Idea).where(Idea.status.in_(("new", "approved"))).order_by(Idea.score.desc(), Idea.id.desc())
        )
        generating = s.scalars(select(Job).where(Job.kind == "ideas.generate", Job.status.in_(("queued", "running"))))
        return {
            "ideas": [i.to_dict() for i in rows],
            "generating": [j.payload["channel_id"] for j in generating],
        }


@router.post("/ideas")
def add_idea(body: IdeaIn):
    with write() as s:
        services.need(s, Channel, body.channel_id)
        idea = Idea(**body.model_dump(), status="approved", score=70)
        s.add(idea)
        s.flush()
        return idea.to_dict()


@router.post("/ideas/generate")
def generate(body: GenerateIn):
    with write() as s:
        channel = services.need(s, Channel, body.channel_id)
        if not channel.niche:
            raise StudioError("Describe the channel's niche first, so the ideas fit.")
        if not services.start_ideas(s, channel, body.count, body.topic, body.trends):
            raise StudioError("Ideas for this channel are already on the way.")
    return {"ok": True}


@router.patch("/ideas/{id_}")
def edit_idea(id_: int, body: IdeaPatch):
    with write() as s:
        idea = services.need(s, Idea, id_)
        if idea.status == "used":
            raise StudioError("This idea is already a video.")
        for key, value in body.model_dump(exclude_none=True).items():
            setattr(idea, key, value)
        return idea.to_dict()


@router.post("/ideas/{id_}/video")
def idea_to_video(id_: int, body: MakeIn | None = None):
    with write() as s:
        return video_dict(services.start_video(s, services.need(s, Idea, id_), body.format if body else None))


@router.get("/videos")
def videos():
    with read() as s:
        rows = s.scalars(select(Video).order_by(Video.updated_at.desc()).limit(300)).all()
        posts = s.scalars(select(Post).where(Post.video_id.in_([v.id for v in rows])))
        by_video: dict[int, list] = {}
        for p in posts:
            by_video.setdefault(p.video_id, []).append({"status": p.status, "scheduled_at": p.scheduled_at})
        return [{**video_dict(v), "posts": by_video.get(v.id, [])} for v in rows]


@router.get("/videos/{id_}")
def video(id_: int):
    with read() as s:
        v = services.need(s, Video, id_)
        posts = s.scalars(select(Post).where(Post.video_id == id_).order_by(Post.scheduled_at))
        source = s.get(Source, v.source_id) if v.source_id else None
        slot = services.free_slot(s, v.channel)
        active = select(Job.id).where(Job.dedupe == f"video.check:{id_}", Job.status.in_(("queued", "running")))
        checking = s.scalar(active)
        events = s.scalars(
            select(Event).where(Event.entity == "video", Event.entity_id == id_).order_by(Event.id.desc()).limit(20)
        )
        return {
            **video_dict(v, full=True),
            "posts": [post_dict(p) for p in posts],
            "source": source.to_dict("words", "path") if source else None,
            "next_slot": slot,
            "checking": checking is not None,
            "facts_current": review.facts_current(v),
            "can_find_footage": v.kind == "clip" or visuals.available(v.channel_id),
            "events": [e.to_dict() for e in events],
        }


@router.patch("/videos/{id_}")
def edit_video(id_: int, body: VideoPatch):
    with write() as s:
        v = services.need(s, Video, id_)
        if s.scalar(select(Post.id).where(Post.video_id == id_, Post.status.in_(("publishing", "published")))):
            raise StudioError("This video has already been posted, so it cannot be changed.")
        script = dict(v.script)
        if body.scenes is not None and v.kind == "narrated":
            script["scenes"] = [x.model_dump() for x in body.scenes]
        if v.kind == "clip":
            for key in ("commentary", "header"):
                if getattr(body, key) is not None:
                    script[key] = getattr(body, key)
        reshaped = v.kind == "narrated" and body.format is not None and body.format != v.format
        if reshaped:
            services.check_format(v.channel, body.format)
        changed = script != v.script or reshaped
        if changed:
            real = script != v.script
            placeholder = v.placeholder
            services.attach_script(v, script)
            v.placeholder = placeholder and not real
            v.format = body.format if reshaped else v.format
        # Only a note for you to send, so changing it never needs a new render or approval.
        if body.reply is not None and "reply" in v.script:
            v.script = {**v.script, "reply": body.reply}
        for key in ("title", "description", "hashtags", "synthetic"):
            if getattr(body, key) is not None:
                setattr(v, key, getattr(body, key))
        # What was approved is no longer what would be posted.
        if v.status == "approved" and changed:
            for p in s.scalars(select(Post).where(Post.video_id == id_, Post.status == "scheduled")):
                services.cancel(s, p)
            move(v, "review")
        if v.output_path and v.status in ("review", "approved"):
            v.checks = services.run_checks(s, v)
        s.flush()
        return {**video_dict(v, full=True), "needs_render": changed}


@router.post("/videos/{id_}/{action}")
def act(id_: int, action: str, body: RedoIn | None = None):
    with write() as s:
        v = services.need(s, Video, id_)
        if action == "produce":
            for p in s.scalars(select(Post).where(Post.video_id == id_, Post.status == "scheduled")):
                services.cancel(s, p)
            services.produce(s, v)
        elif action == "rewrite":
            services.write_script(s, v, body.feedback if body else "")
        elif action == "approve":
            services.approve(s, v)
        elif action == "reject":
            move(v, "rejected")
            log(s, "video", v.id, f"Rejected '{v.title}'")
        elif action == "retry":
            if v.status != "failed":
                raise StudioError("Only a failed video can be retried.")
            if v.kind == "narrated" and not v.script.get("scenes"):
                services.write_script(s, v)
            else:
                services.produce(s, v)
        else:
            raise StudioError("Unknown action.")
        s.flush()
        return video_dict(v)


@router.post("/videos/{id_}/posts/schedule")
def schedule(id_: int, body: ScheduleIn):
    with write() as s:
        v = services.need(s, Video, id_)
        posts = [services.schedule(s, v, services.need(s, Channel, c), body.at) for c in body.channel_ids]
        return [post_dict(p) for p in posts]


@router.get("/posts")
def posts(start: float, end: float):
    with read() as s:
        rows = s.scalars(
            select(Post)
            .where(Post.scheduled_at >= start, Post.scheduled_at < end, Post.status != "cancelled")
            .order_by(Post.scheduled_at)
        )
        return [post_dict(p) for p in rows]


@router.post("/posts/{id_}/cancel")
def cancel(id_: int):
    with write() as s:
        services.cancel(s, services.need(s, Post, id_))
    return {"ok": True}


@router.post("/posts/{id_}/reschedule")
def reschedule(id_: int, body: RescheduleIn):
    """Move a post, or retry one that failed or was missed."""
    with write() as s:
        p = services.need(s, Post, id_)
        return post_dict(services.schedule(s, p.video, p.channel, body.at))


@router.post("/posts/{id_}/now")
def post_now(id_: int):
    with write() as s:
        p = services.schedule(s, services.need(s, Post, id_).video, services.need(s, Post, id_).channel, time.time())
        enqueue(s, "post.publish", str(p.id), {"post_id": p.id}, max_attempts=6)
        return post_dict(p)
