"""Local speech to text with word timings. The model downloads once, on first use."""

from __future__ import annotations

import subprocess
from functools import lru_cache

import numpy as np

from ..domain.errors import PermanentError, RetryableError
from ..infra.settings import get_settings


@lru_cache
def _model():
    from faster_whisper import WhisperModel

    folder = get_settings().data_dir / "models"
    try:
        return WhisperModel(get_settings().whisper_model, device="cpu", compute_type="int8", download_root=str(folder))
    except Exception as e:
        raise RetryableError(f"Could not load the transcription model: {e}") from e


def _audio(path: str) -> np.ndarray:
    """Decode with ffmpeg: faster-whisper's own decoder breaks with some PyAV versions."""
    cmd = [
        "ffmpeg",
        "-loglevel",
        "error",
        "-nostdin",
        "-i",
        path,
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-f",
        "f32le",
        "-",
    ]
    done = subprocess.run(cmd, capture_output=True, timeout=3600)
    if done.returncode:
        raise PermanentError("The sound in this footage could not be read.")
    return np.frombuffer(done.stdout, np.float32)


def transcribe(path: str) -> list[list]:
    segments, _ = _model().transcribe(_audio(path), word_timestamps=True, vad_filter=True)
    return [
        [w.word.strip(), round(float(w.start), 2), round(float(w.end), 2)]
        for segment in segments
        for w in segment.words or []
        if w.word.strip()
    ]


def to_lines(words: list[list], max_words: int = 18) -> list[tuple[int, float, float, str]]:
    """Group words into numbered lines so a model can point at moments exactly."""
    lines, current = [], []
    for i, word in enumerate(words):
        current.append(word)
        gap = words[i + 1][1] - word[2] if i + 1 < len(words) else 99
        if word[0][-1] in ".!?" or len(current) >= max_words or gap > 1.2:
            lines.append((len(lines), current[0][1], current[-1][2], " ".join(w[0] for w in current)))
            current = []
    return lines
