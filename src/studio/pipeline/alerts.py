"""Tells your phone when videos or scripts are waiting for you: one alert per batch, not one per video."""

from __future__ import annotations

import hashlib

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..domain.errors import StudioError
from ..domain.models import Channel, Device, Video
from ..infra import webpush
from ..infra.crypto import seal, unseal
from ..infra.db import log, read, write
from ..infra.queue import enqueue

HOLD = 45 * 60  # how long finished videos wait for the rest of their batch


def register(s: Session, endpoint: str, p256dh: str, auth: str, label: str) -> Device:
    if not webpush.allowed(endpoint):
        raise StudioError("This browser's alert service is not supported.")
    try:
        webpush.encrypt(b"check", p256dh, auth)
    except ValueError as e:
        raise StudioError("This browser sent unusable alert keys. Try again.") from e
    key = hashlib.sha256(endpoint.encode()).hexdigest()
    device = s.scalar(select(Device).where(Device.key == key))
    if device is None:
        device = Device(key=key)
        s.add(device)
    device.secret, device.label = seal({"endpoint": endpoint, "p256dh": p256dh, "auth": auth}), label
    s.flush()
    log(s, "alert", device.id, f"Alerts turned on for {label}", "good")
    return device


def queue_for_all(s: Session, title: str, body: str, path: str) -> int:
    ids = s.scalars(select(Device.id)).all()
    for id_ in ids:
        message = {"title": title, "body": body, "path": path}
        enqueue(s, "alert.send", str(id_), {"device_id": id_, "message": message}, max_attempts=5)
    return len(ids)


def _some(titles: list[str]) -> str:
    more = f" and {len(titles) - 3} more" if len(titles) > 3 else ""
    return "\n".join(titles[:3]) + more


def plan(now: float) -> None:
    """Called by the scheduler. Waits for work in progress, so a batch arrives as one alert."""
    with write() as s:
        if s.scalar(select(Device.id).limit(1)) is None:
            return
        ready = s.scalars(
            select(Video)
            .join(Channel, Channel.id == Video.channel_id)
            .where(
                Video.status.in_(("review", "script_review")),
                Video.alerted != Video.status,
                Channel.archived.is_(False),
            )
            .order_by(Video.id)
        ).all()
        if not ready:
            return
        making = s.scalar(select(Video.id).where(Video.status.in_(("scripting", "producing"))).limit(1))
        if making and min(v.updated_at for v in ready) > now - HOLD:
            return
        videos = [v.title for v in ready if v.status == "review"]
        scripts = [v.title for v in ready if v.status == "script_review"]
        parts = [
            f"{len(x)} {name}{'' if len(x) == 1 else 's'}" for x, name in ((videos, "video"), (scripts, "script")) if x
        ]
        queue_for_all(s, f"{' and '.join(parts)} ready for you", _some(videos + scripts), "/#/review")
        for v in ready:
            # Not an edit, so it must not look like the video changed.
            s.execute(update(Video).where(Video.id == v.id).values(alerted=v.status, updated_at=Video.updated_at))


def send(p: dict) -> None:
    with read() as s:
        device = s.get(Device, p["device_id"])
    if device is None:
        return
    try:
        webpush.send(unseal(device.secret), p["message"])
    except webpush.Gone:
        with write() as s:
            row = s.get(Device, device.id)
            if row:
                log(s, "alert", row.id, f"Alerts stopped for {row.label}: it no longer accepts them", "warn")
                s.delete(row)
