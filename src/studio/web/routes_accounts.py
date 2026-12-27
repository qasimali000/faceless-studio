"""Channels, connected accounts and system status."""

from __future__ import annotations

import secrets
import subprocess
import sys
import time
from functools import lru_cache

from cryptography.fernet import InvalidToken
from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy import func, select

from ..domain.errors import StudioError
from ..domain.models import RIGHTS, Channel, Connection, Event, Job, Post
from ..infra.crypto import seal, unseal
from ..infra.db import log, read, write
from ..infra.settings import get_settings
from ..pipeline import services
from ..providers import claude_plan, kokoro, llm
from ..publishing import PLATFORM_APIS
from .schemas import ChannelIn

router = APIRouter()


def _apply(s, channel: Channel, body: ChannelIn) -> None:
    if body.connection_id is not None:
        connection = services.need(s, Connection, body.connection_id)
        if connection.platform != body.platform:
            raise StudioError("That account belongs to the other platform.")
    if body.mode == "live" and body.connection_id is None:
        raise StudioError("Connect an account before going live.")
    if body.kind == "clips" and body.autopilot:
        raise StudioError("Autopilot is only for narrated channels. Clips need you to choose the moments.")
    if body.autopilot and not (body.slot_days and body.slot_times and body.niche):
        raise StudioError("Autopilot needs a niche and at least one posting slot.")
    for key, value in body.model_dump().items():
        setattr(channel, key, value)


@router.get("/api/channels")
def channels():
    with read() as s:
        stats = dict(
            s.execute(
                select(Post.channel_id, func.count(Post.id))
                .where(Post.status == "published", Post.mode == "live")
                .group_by(Post.channel_id)
            ).all()
        )
        views: dict[int, int] = {}
        for channel_id, metrics in s.execute(select(Post.channel_id, Post.metrics).where(Post.mode == "live")):
            views[channel_id] = views.get(channel_id, 0) + metrics.get("views", 0)
        rows = s.scalars(select(Channel).where(Channel.archived.is_(False)).order_by(Channel.id))
        return [
            {
                **c.to_dict(),
                "connection": c.connection.label if c.connection else None,
                "connection_ok": c.connection.status == "ok" if c.connection else None,
                "posted": stats.get(c.id, 0),
                "views": views.get(c.id, 0),
                "next_slot": services.free_slot(s, c),
                "library": str(get_settings().library_dir(c.id)),
            }
            for c in rows
        ]


@router.post("/api/channels")
def add_channel(body: ChannelIn):
    with write() as s:
        channel = Channel()
        _apply(s, channel, body)
        s.add(channel)
        s.flush()
        (get_settings().library_dir(channel.id) / "music").mkdir(parents=True, exist_ok=True)
        log(s, "channel", channel.id, f"Created {channel.name}")
        return channel.to_dict()


@router.put("/api/channels/{id_}")
def edit_channel(id_: int, body: ChannelIn):
    with write() as s:
        channel = services.need(s, Channel, id_)
        if (body.platform, body.kind) != (channel.platform, channel.kind):
            raise StudioError("Platform and type are fixed once a channel exists. Create a new one instead.")
        if body.mode != channel.mode:
            log(s, "channel", id_, f"{channel.name} switched to {body.mode}", "warn")
        _apply(s, channel, body)
        return channel.to_dict()


@router.post("/api/channels/{id_}/archive")
def archive_channel(id_: int):
    with write() as s:
        channel = services.need(s, Channel, id_)
        channel.archived, channel.autopilot = True, False
        for post in s.scalars(select(Post).where(Post.channel_id == id_, Post.status == "scheduled")):
            services.cancel(s, post)
        log(s, "channel", id_, f"Archived {channel.name}")
    return {"ok": True}


def _configured(platform: str) -> bool:
    s = get_settings()
    if platform == "youtube":
        return bool(s.youtube_client_id and s.youtube_client_secret)
    return bool(s.meta_app_id and s.meta_app_secret)


@lru_cache
def _mac_voices() -> list[str]:
    if sys.platform != "darwin":
        return []
    out = subprocess.run(["say", "-v", "?"], capture_output=True, text=True, timeout=20).stdout
    return [line.split("  ")[0].strip() for line in out.splitlines() if " en_" in line]


@router.get("/media/voices/{name}")
def voice_sample(name: str):
    return FileResponse(kokoro.sample(name), media_type="audio/wav")


@router.get("/api/system")
def system():
    settings, now = get_settings(), time.time()
    with read() as s:
        jobs = s.scalars(select(Job).order_by(Job.id.desc()).limit(40)).all()
        events = s.scalars(select(Event).order_by(Event.id.desc()).limit(80)).all()
        connections = s.scalars(select(Connection).order_by(Connection.id)).all()
        overdue = s.scalar(
            select(func.count(Job.id)).where(Job.status == "queued", Job.run_at < now - 120, Job.lane == "io")
        )
        return {
            "jobs": [j.to_dict("payload", "dedupe") for j in jobs],
            "events": [e.to_dict() for e in events],
            "connections": [c.to_dict("secret") for c in connections],
            "workers_stalled": overdue > 0,
            "rights": RIGHTS,
            "voices": _mac_voices(),
            "kokoro": kokoro.VOICES,
            "writer": llm.get_writer().name,
            "providers": {
                "plan": claude_plan.available(),
                "claude": llm.claude_available(),
                "gemini": bool(settings.gemini_key),
                "elevenlabs": bool(settings.elevenlabs_key),
                "pixabay": bool(settings.pixabay_key),
                "pexels": bool(settings.pexels_key),
                "youtube": _configured("youtube"),
                "instagram": _configured("instagram"),
            },
        }


@router.post("/api/connections/{id_}/remove")
def remove_connection(id_: int):
    with write() as s:
        connection = services.need(s, Connection, id_)
        for channel in s.scalars(select(Channel).where(Channel.connection_id == id_)):
            channel.connection_id, channel.mode = None, "sandbox"
        log(s, "connection", id_, f"Disconnected {connection.label}", "warn")
        s.flush()
        s.delete(connection)
    return {"ok": True}


@router.get("/oauth/{platform}/start")
def oauth_start(platform: str):
    if platform not in PLATFORM_APIS or not _configured(platform):
        raise StudioError("Add this platform's app keys to .env first. See docs/SETUP.md.")
    nonce = secrets.token_urlsafe(24)
    response = RedirectResponse(PLATFORM_APIS[platform].login_url(seal({"nonce": nonce})))
    response.set_cookie("studio_oauth", nonce, max_age=900, httponly=True, samesite="lax")
    return response


@router.get("/oauth/{platform}/callback")
def oauth_callback(platform: str, request: Request, state: str = "", code: str = "", error: str = ""):
    if platform not in PLATFORM_APIS:
        raise StudioError("Unknown platform.")
    try:
        nonce = unseal(state, ttl=900)["nonce"]
    except (InvalidToken, KeyError, ValueError) as e:
        raise StudioError("This sign-in link has expired. Start again.") from e
    if not secrets.compare_digest(nonce, request.cookies.get("studio_oauth", "")):
        raise StudioError("This sign-in was started somewhere else. Start again.")
    if error or not code:
        return RedirectResponse("/#/accounts?result=cancelled")
    accounts = PLATFORM_APIS[platform].finish_login(code.removesuffix("#_"))
    with write() as s:
        for a in accounts:
            row = s.scalar(
                select(Connection).where(Connection.platform == platform, Connection.external_id == a["external_id"])
            )
            if row is None:
                row = Connection(platform=platform, external_id=a["external_id"])
                s.add(row)
            row.label, row.secret, row.status = a["label"], seal(a["secret"]), "ok"
            s.flush()
            log(s, "connection", row.id, f"Connected {row.label}", "good")
    response = RedirectResponse("/#/accounts?result=connected")
    response.delete_cookie("studio_oauth")
    return response
