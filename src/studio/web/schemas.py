"""Validation for everything the browser sends."""

from __future__ import annotations

import re
from typing import Annotated, Literal
from zoneinfo import available_timezones

from pydantic import BaseModel, Field, StringConstraints, field_validator

from ..domain.models import RIGHTS

Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Color = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]
Tag = Annotated[str, StringConstraints(pattern=r"^\w{1,60}$")]


class Style(BaseModel):
    voice_provider: Literal["kokoro", "macos", "elevenlabs"] = "macos"
    voice: Annotated[str, StringConstraints(pattern=r"^(\w[\w ()\-]{0,59})?$")] = ""
    language: Annotated[str, StringConstraints(max_length=40)] = ""
    format: Literal["short", "long"] = "short"  # what autopilot makes
    seconds: int = Field(60, ge=10, le=180)
    long_seconds: int = Field(480, ge=180, le=1800)
    accent: Color = "#FFD60A"
    colors: list[Color] = Field(["#17324D", "#C8553D"], min_length=1, max_length=4)
    fit: Literal["crop", "blur"] = "blur"
    hashtags: list[Tag] = Field([], max_length=20)
    synthetic: bool = False
    news: bool = False  # research ideas and scripts on the web
    visuals: Literal["stock", "animated", "proof"] = "stock"
    cta: Literal["", "comment", "follow", "none"] = ""  # empty: comment on Instagram, nothing on YouTube
    watch: list[Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._]{1,30}$")]] = Field([], max_length=10)


class ChannelIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    platform: Literal["youtube", "instagram"]
    kind: Literal["narrated", "clips"]
    niche: Text = ""
    audience: Text = ""
    tone: Text = ""
    style: Style = Style()
    slot_days: list[Annotated[int, Field(ge=0, le=6)]] = [0, 1, 2, 3, 4, 5, 6]
    slot_times: list[Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]] = ["18:00"]
    timezone: str = "UTC"
    mode: Literal["sandbox", "live"] = "sandbox"
    privacy: Literal["public", "unlisted", "private"] = "public"
    autopilot: bool = False
    auto_approve: bool = False
    review_scripts: bool = True
    connection_id: int | None = None

    @field_validator("timezone")
    @classmethod
    def _zone(cls, value: str) -> str:
        if value not in available_timezones():
            raise ValueError("Unknown timezone")
        return value

    @field_validator("slot_days", "slot_times")
    @classmethod
    def _unique(cls, value: list) -> list:
        return sorted(set(value))


class IdeaIn(BaseModel):
    channel_id: int
    title: Title
    hook: Text = ""
    angle: Text = ""


class IdeaPatch(BaseModel):
    title: Title | None = None
    hook: Text | None = None
    angle: Text | None = None
    status: Literal["new", "approved", "archived"] | None = None


class GenerateIn(BaseModel):
    channel_id: int
    count: int = Field(8, ge=1, le=20)
    topic: Text = ""
    trends: bool = False


class SceneIn(BaseModel):
    narration: Text
    visual_query: Text = ""
    on_screen: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] = ""


class VideoPatch(BaseModel):
    title: Title | None = None
    description: Text | None = None
    hashtags: list[Tag] | None = None
    synthetic: bool | None = None
    scenes: list[SceneIn] | None = Field(None, max_length=300)
    format: Literal["short", "long"] | None = None
    commentary: Text | None = None
    header: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None = None
    reply: Annotated[str, StringConstraints(max_length=1000)] | None = None


class MakeIn(BaseModel):
    format: Literal["short", "long"] | None = None


class RedoIn(BaseModel):
    feedback: Text = ""


class ScheduleIn(BaseModel):
    channel_ids: list[int] = Field(min_length=1, max_length=50)
    at: float | None = Field(None, gt=0)


class RescheduleIn(BaseModel):
    at: float | None = Field(None, gt=0)


class RightsIn(BaseModel):
    title: Title
    rights: str
    rights_note: Text = ""
    credit: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""

    @field_validator("rights")
    @classmethod
    def _rights(cls, value: str) -> str:
        if value not in RIGHTS:
            raise ValueError("Choose what gives you the right to use this footage")
        return value


class SourcePathIn(RightsIn):
    path: str


class HighlightPatch(BaseModel):
    title: Title | None = None
    header: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None = None
    commentary: Text | None = None
    start: float | None = Field(None, ge=0)
    end: float | None = Field(None, gt=0)
    status: Literal["new", "dismissed"] | None = None


class ClipIn(BaseModel):
    channel_id: int


def clean_name(name: str) -> str:
    return re.sub(r"[^\w.\- ]", "_", name)[:120]
