"""Footage, highlights and media files."""

from __future__ import annotations

import re
import uuid
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import ValidationError
from sqlalchemy import select

from ..domain.errors import StudioError
from ..domain.models import Channel, Highlight, Source, Video
from ..infra.db import log, read, write
from ..infra.settings import get_settings
from ..pipeline import services
from ..pipeline.handlers import retry_source
from ..providers.media import probe
from ..providers.visuals import VIDEO_TYPES
from .routes_content import video_dict
from .schemas import ClipIn, HighlightPatch, RightsIn, SourcePathIn

router = APIRouter()


def _add(path: Path, body: RightsIn) -> dict:
    info = probe(path)
    if not info.width or not info.has_audio:
        raise StudioError("The footage needs both picture and sound.")
    with write() as s:
        source = Source(
            title=body.title,
            path=str(path),
            duration=info.duration,
            rights=body.rights,
            rights_note=body.rights_note,
            credit=body.credit,
            status="new",
        )
        s.add(source)
        s.flush()
        retry_source(s, source)
        log(s, "source", source.id, f"Added footage '{source.title}'")
        s.flush()
        return source.to_dict("words", "path")


@router.get("/api/sources")
def sources():
    with read() as s:
        picks: dict[int, list] = {}
        for h in s.scalars(select(Highlight).where(Highlight.status != "dismissed").order_by(Highlight.score.desc())):
            picks.setdefault(h.source_id, []).append(h.to_dict())
        rows = s.scalars(select(Source).order_by(Source.id.desc()))
        return [{**x.to_dict("words", "path"), "highlights": picks.get(x.id, [])} for x in rows]


@router.post("/api/sources/path")
def add_path(body: SourcePathIn):
    """Use a file already on this computer without copying it."""
    path = Path(body.path.strip().strip("'\"")).expanduser().resolve()
    if path.suffix.lower() not in VIDEO_TYPES:
        raise StudioError("Use an mp4, mov, m4v, webm or mkv file.")
    if not path.is_file():
        raise StudioError("There is no file at that path.")
    return _add(path, body)


@router.post("/api/sources/upload")
def add_upload(
    file: UploadFile = File(),
    title: str = Form(),
    rights: str = Form(),
    rights_note: str = Form(""),
    credit: str = Form(""),
):
    try:
        body = RightsIn(title=title, rights=rights, rights_note=rights_note, credit=credit)
    except ValidationError as e:
        raise HTTPException(422, e.errors()[0]["msg"]) from e
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in VIDEO_TYPES:
        raise StudioError("Use an mp4, mov, m4v, webm or mkv file.")
    folder = get_settings().data_dir / "sources"
    folder.mkdir(exist_ok=True)
    path = folder / f"{uuid.uuid4().hex}{suffix}"
    try:
        with path.open("wb") as handle:
            while chunk := file.file.read(1 << 20):
                handle.write(chunk)
        return _add(path, body)
    except Exception:
        path.unlink(missing_ok=True)
        raise


@router.post("/api/sources/{id_}/analyse")
def analyse(id_: int):
    with write() as s:
        retry_source(s, services.need(s, Source, id_))
    return {"ok": True}


@router.patch("/api/highlights/{id_}")
def edit_highlight(id_: int, body: HighlightPatch):
    with write() as s:
        h = services.need(s, Highlight, id_)
        for key, value in body.model_dump(exclude_none=True).items():
            setattr(h, key, value)
        if not 3 <= h.end - h.start <= 180 or h.end > services.need(s, Source, h.source_id).duration + 0.5:
            raise StudioError("A clip must be 3 to 180 seconds long and inside the footage.")
        return h.to_dict()


@router.post("/api/highlights/{id_}/clip")
def clip(id_: int, body: ClipIn):
    with write() as s:
        channel = services.need(s, Channel, body.channel_id)
        return video_dict(services.make_clip(s, services.need(s, Highlight, id_), channel))


def _file(path: str, download_as: str | None = None) -> FileResponse:
    if not path or not Path(path).is_file():
        raise HTTPException(404)
    return FileResponse(path, filename=download_as)


@router.get("/media/videos/{id_}")
def video_file(id_: int, download: bool = False):
    with read() as s:
        video = services.need(s, Video, id_)
        path, title = video.output_path, video.title
    if not download:
        return _file(path)
    # The title becomes the file name, so keep only what is safe in one.
    name = " ".join(re.sub(r"[^\w \-]", "", title).split())[:80] or f"video-{id_}"
    return _file(path, f"{name}.mp4")


@router.get("/media/thumbs/{id_}")
def thumb_file(id_: int):
    with read() as s:
        return _file(services.need(s, Video, id_).thumb_path)


@router.get("/media/sources/{id_}")
def source_file(id_: int):
    with read() as s:
        return _file(services.need(s, Source, id_).path)
