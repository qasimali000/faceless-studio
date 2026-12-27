"""Approving in one sitting, choosing covers, checking again, and phone alerts."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select

from ..domain.errors import StudioError
from ..domain.models import Device, Video
from ..infra import webpush
from ..infra.db import log, read, write
from ..pipeline import alerts, batch, review, services

router = APIRouter()
STATIC = Path(__file__).parent / "static"
Key = Annotated[str, StringConstraints(max_length=200, pattern=r"^[A-Za-z0-9_\-]+=*$")]


class ApproveIn(BaseModel):
    video_ids: list[int] = Field(min_length=1, max_length=60)


class CoverIn(BaseModel):
    at: float = Field(ge=0)


class HookIn(BaseModel):
    number: int = Field(ge=1, le=5)


class DeviceIn(BaseModel):
    endpoint: Annotated[str, StringConstraints(max_length=2000)]
    p256dh: Key
    auth: Key


@router.get("/api/review")
def waiting():
    with read() as s:
        rows, slots = batch.waiting(s), {}
        for _, c in rows:
            if c.id not in slots:
                slots[c.id] = batch.free_slots(s, c, sum(1 for _, x in rows if x.id == c.id))
        scripts = s.scalars(select(Video).where(Video.status == "script_review").order_by(Video.id))
        return {
            "videos": [
                {
                    **v.to_dict("output_path", "thumb_path", "script"),
                    "has_file": True,
                    "stamp": int(v.updated_at),
                    "words": [x["narration"] for x in v.script.get("scenes", [])],
                    "facts": len(v.script.get("facts", {}).get("claims", [])) if review.facts_current(v) else None,
                    "live": c.mode == "live",
                    "public": c.privacy == "public",
                    "channel": c.name,
                }
                for v, c in rows
            ],
            "slots": slots,
            "scripts": [{"id": v.id, "title": v.title, "channel_id": v.channel_id} for v in scripts],
        }


@router.post("/api/review/approve")
def approve(body: ApproveIn):
    with write() as s:
        return batch.approve(s, body.video_ids)


@router.post("/api/review/{id_}/check")
def check(id_: int):
    with write() as s:
        services.check_again(s, services.need(s, Video, id_))
    return {"ok": True}


@router.post("/api/review/{id_}/cover")
def cover(id_: int, body: CoverIn):
    review.set_cover(id_, body.at)
    return {"ok": True}


@router.post("/api/review/{id_}/hook")
def hook(id_: int, body: HookIn):
    with write() as s:
        review.use_hook(services.need(s, Video, id_), body.number)
    return {"ok": True}


def _device_name(agent: str) -> str:
    for word, name in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android phone"), ("Macintosh", "Mac")):
        if word in agent:
            return name
    return "Browser"


@router.get("/api/alerts")
def alert_status():
    with read() as s:
        devices = s.scalars(select(Device).order_by(Device.id))
        return {"key": webpush.public_key(), "devices": [d.to_dict("secret", "key") for d in devices]}


@router.post("/api/alerts")
def alert_on(body: DeviceIn, request: Request):
    with write() as s:
        name = _device_name(request.headers.get("user-agent", ""))
        return alerts.register(s, body.endpoint, body.p256dh, body.auth, name).to_dict("secret", "key")


@router.post("/api/alerts/test")
def alert_test():
    with write() as s:
        if not alerts.queue_for_all(s, "Alerts are working", "You will hear when videos are ready.", "/#/review"):
            raise StudioError("Turn on alerts on a device first.")
    return {"ok": True}


@router.post("/api/alerts/{id_}/remove")
def alert_off(id_: int):
    with write() as s:
        device = services.need(s, Device, id_)
        log(s, "alert", id_, f"Alerts turned off for {device.label}")
        s.delete(device)
    return {"ok": True}


@router.get("/sw.js")
def worker():
    """At the top level, because a service worker only covers what is below it."""
    return FileResponse(STATIC / "sw.js", media_type="text/javascript")
