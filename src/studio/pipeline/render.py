"""One renderer for both production lines: a list of segments in, a finished MP4 out."""

from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from pathlib import Path

from ..domain.formats import SHORT, Format
from ..providers.media import FPS, ffmpeg, probe
from ..providers.voice import Word
from .captions import caption_track, header_track


@dataclass
class Segment:
    video: Path
    seconds: float
    video_start: float = 0
    audio: Path | None = None
    audio_start: float = 0
    fit: str = "crop"  # crop fills the frame, blur shows the whole picture
    dim: bool = False
    header: str = ""
    words: list[Word] = field(default_factory=list)  # relative to the segment start

    @property
    def length(self) -> float:
        return max(math.ceil(self.seconds * FPS - 1e-6), 1) / FPS


def _picture(fit: str, dim: bool, fmt: Format) -> str:
    w, h = fmt.width, fmt.height
    if fit == "blur":
        chain = (
            f"[0:v]split[a][b];[a]scale={w // 4}:{h // 4}:force_original_aspect_ratio=increase,"
            f"crop={w // 4}:{h // 4},gblur=sigma=12,scale={w}:{h},eq=brightness=-0.12[bg];"
            f"[b]scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2[fg];"
            "[bg][fg]overlay=(W-w)/2:(H-h)/2"
        )
    else:
        chain = f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"
    if dim:
        chain += ",gblur=sigma=14,eq=brightness=-0.18"
    return chain + f",setsar=1,fps={FPS},format=yuv420p[v]"


def _segment(seg: Segment, out: Path, fmt: Format) -> None:
    video = ["-stream_loop", -1] if seg.video_start == 0 else []
    video += ["-ss", f"{seg.video_start:.3f}", "-i", seg.video]
    if seg.audio and probe(seg.audio).has_audio:
        audio = ["-ss", f"{seg.audio_start:.3f}", "-i", seg.audio]
    else:
        audio = ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    ffmpeg(
        *video, *audio,
        "-filter_complex",
        _picture(seg.fit, seg.dim, fmt) + ";[1:a]aresample=48000,aformat=channel_layouts=stereo,apad[a]",
        "-map", "[v]", "-map", "[a]", "-t", f"{seg.length:.4f}",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", 14, "-c:a", "pcm_s16le", out,
    )  # fmt: skip


def render(
    segments: list[Segment], out: Path, work: Path, accent: str, music: Path | None = None, fmt: Format = SHORT,
    pill: bool = False,
) -> float:
    """Render to `out` and return its length. The file only appears once it is complete."""
    work.mkdir(parents=True, exist_ok=True)
    parts, words, headers, at = [], [], [], 0.0
    for i, seg in enumerate(segments):
        part = work / f"part_{i:03d}.mov"
        _segment(seg, part, fmt)
        parts.append(part)
        words += [(w, at + a, at + min(b, seg.length)) for w, a, b in seg.words if a < seg.length]
        headers.append((at, at + seg.length, seg.header))
        at += seg.length
    listing = work / "parts.txt"
    listing.write_text("\n".join(f"file '{p.name}'" for p in parts))

    inputs = []
    for track in (listing, caption_track(words, accent, at, work, fmt, pill), header_track(headers, at, work, fmt)):
        inputs += ["-f", "concat", "-safe", 0, "-i", track]
    sound = "[0:a]"
    chain = (
        f"[0:v][1:v]overlay=0:{fmt.caption_y}:eof_action=pass[x];"
        f"[x][2:v]overlay=0:{fmt.header_y}:eof_action=pass,format=yuv420p[v];"
    )
    if music:
        inputs += ["-stream_loop", -1, "-i", music]
        chain += "[3:a]aresample=48000,volume=0.10[m];[0:a][m]amix=inputs=2:duration=first:normalize=0[mix];"
        sound = "[mix]"
    chain += f"{sound}loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]"
    temp = work / "final.mp4"
    ffmpeg(
        *inputs, "-filter_complex", chain, "-map", "[v]", "-map", "[a]", "-t", f"{at:.4f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", 20, "-maxrate", "12M", "-bufsize", "24M",
        "-r", FPS, "-g", FPS * 2, "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", temp,
    )  # fmt: skip
    os.replace(temp, out)
    return probe(out).duration


def thumbnail(video: Path, at: float, out: Path) -> None:
    ffmpeg("-ss", f"{at:.2f}", "-i", video, "-frames:v", 1, "-q:v", 3, out)
