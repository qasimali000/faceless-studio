"""Uses the real ffmpeg, because mocked rendering hides the bugs that matter."""

import random

import httpx
import numpy as np
import pytest

from studio.domain.errors import PermanentError
from studio.pipeline.captions import group
from studio.pipeline.render import Segment, render, thumbnail
from studio.providers import transcribe, visuals
from studio.providers.media import ffmpeg, probe
from studio.providers.voice import spread, words_from_characters


@pytest.fixture
def footage(tmp_path):
    """Two seconds of landscape test footage with a tone."""
    out = tmp_path / "in.mp4"
    video, tone = "testsrc=s=640x360:d=2:r=25", "sine=d=2"
    ffmpeg("-f", "lavfi", "-i", video, "-f", "lavfi", "-i", tone, "-pix_fmt", "yuv420p", "-shortest", out)
    return out


def test_render_mixed_segments(tmp_path, footage):
    bg = visuals.gradient(1, ["#17324D", "#C8553D"], tmp_path / "bg.mp4", random.Random(1))
    segments = [
        Segment(bg, 1.01, header="A header", words=[("Hello", 0, 0.5), ("there.", 0.5, 0.9)]),
        Segment(footage, 1.2, 0.5, footage, 0.5, "blur", words=[("Clip", 0.1, 0.4)]),
    ]
    out = tmp_path / "out.mp4"
    length = render(segments, out, tmp_path / "work", "#FFD60A")
    info = probe(out)
    assert (info.width, info.height, info.has_audio) == (1080, 1920, True)
    assert length == pytest.approx(sum(s.length for s in segments), abs=0.1)
    thumbnail(out, 0.5, tmp_path / "t.jpg")
    assert (tmp_path / "t.jpg").stat().st_size > 1000


def test_audio_decodes_for_transcription(footage):
    audio = transcribe._audio(str(footage))
    assert audio.dtype == np.float32 and len(audio) == pytest.approx(32000, rel=0.05)


def test_unreadable_file_is_a_clear_error(tmp_path):
    (tmp_path / "x.mp4").write_text("not a video")
    with pytest.raises(PermanentError, match="not a readable"):
        probe(tmp_path / "x.mp4")


def test_word_timings_cover_the_speech():
    words = spread("One two, three.", 1, 4)
    assert words[0][1] == 1 and words[-1][2] == pytest.approx(4)
    timing = {
        "characters": list("Hi yo"),
        "character_start_times_seconds": [0, 1, 2, 3, 4],
        "character_end_times_seconds": [1, 2, 3, 4, 5],
    }
    assert words_from_characters(timing) == [("Hi", 0, 2), ("yo", 3, 5)]


def test_captions_break_at_sentences():
    words = [("One", 0, 1), ("two.", 1, 2), ("Three", 2, 3)]
    assert [len(g) for g in group(words)] == [2, 1]


def test_unrelated_background_is_dropped(monkeypatch):
    import importlib

    from studio.providers import research

    research = importlib.reload(research)  # the suite stubs background(); test the real one
    page = {"title": "List of PlayStation 5 games", "fullurl": "u", "extract": "text"}
    reply = httpx.Response(200, json={"query": {"pages": {"1": page}}}, request=httpx.Request("GET", "http://x"))
    monkeypatch.setattr(httpx, "get", lambda *a, **k: reply)
    assert research.background("why planets spin backwards") == []
