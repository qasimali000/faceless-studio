"""Allowed video lifecycle moves."""

from __future__ import annotations

from .errors import InvalidTransition

VIDEO = {
    "draft": {"scripting", "producing"},
    "scripting": {"script_review", "producing", "failed"},
    "script_review": {"producing", "scripting", "rejected"},
    "producing": {"review", "failed"},
    "review": {"approved", "producing", "scripting", "rejected"},
    "approved": {"review", "producing"},
    "rejected": {"producing", "scripting", "review"},
    "failed": {"scripting", "producing", "rejected"},
}


def move(video, to: str) -> None:
    if to not in VIDEO.get(video.status, set()):
        raise InvalidTransition(f"A video that is '{video.status}' cannot become '{to}'.")
    video.status = to
    if to in ("scripting", "producing"):
        video.alerted = ""  # it will need you again when it comes back
    if to != "failed":
        video.error = ""
