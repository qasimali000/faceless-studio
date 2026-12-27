"""Persistent entities. Times are UTC epoch seconds."""

from __future__ import annotations

import time

from sqlalchemy import JSON, Float, ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

PLATFORMS = ("youtube", "instagram")
CHANNEL_KINDS = ("narrated", "clips")
RIGHTS = {
    "own": "I made it",
    "licensed": "Licensed",
    "permission": "Creator gave permission",
    "campaign": "Official clipping campaign",
}


class Base(DeclarativeBase):
    type_annotation_map = {dict: JSON, list: JSON}

    def to_dict(self, *exclude: str) -> dict:
        return {c.key: getattr(self, c.key) for c in self.__table__.columns if c.key not in exclude}


class Connection(Base):
    __tablename__ = "connections"
    __table_args__ = (UniqueConstraint("platform", "external_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    platform: Mapped[str] = mapped_column(String(20))
    external_id: Mapped[str] = mapped_column(String(100))
    label: Mapped[str] = mapped_column(String(200))
    secret: Mapped[str] = mapped_column(Text)  # encrypted JSON, never sent to the browser
    status: Mapped[str] = mapped_column(String(20), default="ok")  # ok | expired
    created_at: Mapped[float] = mapped_column(default=time.time)


class Channel(Base):
    __tablename__ = "channels"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    platform: Mapped[str] = mapped_column(String(20))
    kind: Mapped[str] = mapped_column(String(20))
    niche: Mapped[str] = mapped_column(Text, default="")
    audience: Mapped[str] = mapped_column(Text, default="")
    tone: Mapped[str] = mapped_column(Text, default="")
    style: Mapped[dict] = mapped_column(default=dict)
    slot_days: Mapped[list] = mapped_column(default=list)  # 0 = Monday
    slot_times: Mapped[list] = mapped_column(default=list)  # "18:00"
    timezone: Mapped[str] = mapped_column(String(60), default="UTC")
    mode: Mapped[str] = mapped_column(String(10), default="sandbox")  # sandbox | live
    privacy: Mapped[str] = mapped_column(String(10), default="public")
    autopilot: Mapped[bool] = mapped_column(default=False)
    auto_approve: Mapped[bool] = mapped_column(default=False)
    review_scripts: Mapped[bool] = mapped_column(default=True)
    connection_id: Mapped[int | None] = mapped_column(ForeignKey("connections.id"))
    archived: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[float] = mapped_column(default=time.time)
    connection: Mapped[Connection | None] = relationship()


class Idea(Base):
    __tablename__ = "ideas"
    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    hook: Mapped[str] = mapped_column(Text, default="")
    angle: Mapped[str] = mapped_column(Text, default="")
    subject: Mapped[str] = mapped_column(String(200), default="")  # Wikipedia article title
    sources: Mapped[list] = mapped_column(JSON, default=list)  # news ideas: dated links
    score: Mapped[int] = mapped_column(default=50)
    status: Mapped[str] = mapped_column(String(20), default="new")  # new|approved|used|archived
    origin: Mapped[str] = mapped_column(String(20), default="manual")  # manual|claude|demo
    created_at: Mapped[float] = mapped_column(default=time.time)


class Source(Base):
    __tablename__ = "sources"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    path: Mapped[str] = mapped_column(Text)
    duration: Mapped[float] = mapped_column(Float, default=0)
    rights: Mapped[str] = mapped_column(String(20))
    rights_note: Mapped[str] = mapped_column(Text, default="")
    credit: Mapped[str] = mapped_column(String(200), default="")
    words: Mapped[list] = mapped_column(default=list)  # [[text, start, end], ...]
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued|working|ready|failed
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[float] = mapped_column(default=time.time)


class Highlight(Base):
    __tablename__ = "highlights"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id"), index=True)
    start: Mapped[float]
    end: Mapped[float]
    title: Mapped[str] = mapped_column(String(200))
    header: Mapped[str] = mapped_column(String(200), default="")
    commentary: Mapped[str] = mapped_column(Text, default="")
    reason: Mapped[str] = mapped_column(Text, default="")
    score: Mapped[int] = mapped_column(default=50)
    status: Mapped[str] = mapped_column(String(20), default="new")  # new|used|dismissed


class Video(Base):
    __tablename__ = "videos"
    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # narrated | clip
    format: Mapped[str] = mapped_column(String(10), default="short", server_default="short")  # short | long
    idea_id: Mapped[int | None] = mapped_column(ForeignKey("ideas.id"))
    source_id: Mapped[int | None] = mapped_column(ForeignKey("sources.id"))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    hashtags: Mapped[list] = mapped_column(default=list)
    script: Mapped[dict] = mapped_column(default=dict)
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)
    stage: Mapped[str] = mapped_column(String(60), default="")
    error: Mapped[str] = mapped_column(Text, default="")
    output_path: Mapped[str] = mapped_column(Text, default="")
    thumb_path: Mapped[str] = mapped_column(Text, default="")
    duration: Mapped[float] = mapped_column(Float, default=0)
    placeholder: Mapped[bool] = mapped_column(default=False)
    synthetic: Mapped[bool] = mapped_column(default=False)  # realistic AI media, disclosed on upload
    checks: Mapped[list] = mapped_column(default=list)
    alerted: Mapped[str] = mapped_column(String(20), default="", server_default="")  # status last sent to your phone
    created_at: Mapped[float] = mapped_column(default=time.time)
    updated_at: Mapped[float] = mapped_column(default=time.time, onupdate=time.time)
    channel: Mapped[Channel] = relationship()
    source: Mapped[Source | None] = relationship()


class Post(Base):
    __tablename__ = "posts"
    __table_args__ = (UniqueConstraint("video_id", "channel_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id"), index=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id"), index=True)
    scheduled_at: Mapped[float] = mapped_column(index=True)
    # scheduled|publishing|published|failed|missed|cancelled
    status: Mapped[str] = mapped_column(String(20), default="scheduled", index=True)
    mode: Mapped[str] = mapped_column(String(10), default="")  # mode it actually ran in
    external_id: Mapped[str] = mapped_column(String(100), default="")
    url: Mapped[str] = mapped_column(Text, default="")
    resume: Mapped[dict] = mapped_column(default=dict)  # upload session state
    note: Mapped[str] = mapped_column(Text, default="")
    error: Mapped[str] = mapped_column(Text, default="")
    metrics: Mapped[dict] = mapped_column(default=dict)
    published_at: Mapped[float | None]
    video: Mapped[Video] = relationship()
    channel: Mapped[Channel] = relationship()


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        Index("ix_jobs_claim", "status", "lane", "run_at"),
        Index(
            "uq_jobs_active",
            "dedupe",
            unique=True,
            sqlite_where=text("status IN ('queued','running')"),
            postgresql_where=text("status IN ('queued','running')"),
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(40))
    lane: Mapped[str] = mapped_column(String(10))  # cpu | io
    payload: Mapped[dict] = mapped_column(default=dict)
    dedupe: Mapped[str] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(12), default="queued")  # queued|running|done|failed
    run_at: Mapped[float] = mapped_column(default=time.time)
    attempts: Mapped[int] = mapped_column(default=0)
    max_attempts: Mapped[int] = mapped_column(default=4)
    worker: Mapped[str] = mapped_column(String(80), default="")
    lease_until: Mapped[float] = mapped_column(default=0)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[float] = mapped_column(default=time.time)
    finished_at: Mapped[float | None]


class Device(Base):
    """A phone or browser that asked for alerts."""

    __tablename__ = "devices"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True)  # fingerprint of its address
    secret: Mapped[str] = mapped_column(Text)  # encrypted address and keys
    label: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[float] = mapped_column(default=time.time)


class Event(Base):
    """Append-only history of everything that happened."""

    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[float] = mapped_column(default=time.time, index=True)
    level: Mapped[str] = mapped_column(String(10), default="info")  # info|good|warn|error
    entity: Mapped[str] = mapped_column(String(20))
    entity_id: Mapped[int | None]
    message: Mapped[str] = mapped_column(Text)
