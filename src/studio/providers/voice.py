"""Text to speech. Every provider returns a WAV file and word timings."""

from __future__ import annotations

import base64
import re
import subprocess
import sys
from pathlib import Path
from typing import Protocol

import httpx

from ..domain.errors import PermanentError, RetryableError
from ..infra.settings import get_settings
from .kokoro import KokoroVoice
from .media import ffmpeg, probe

Word = tuple[str, float, float]


class Voice(Protocol):
    def speak(self, text: str, voice: str, out: Path) -> list[Word]: ...


def spread(text: str, start: float, end: float) -> list[Word]:
    """Estimate word timings from word length when the provider gives none."""
    words = text.split()
    weights = [len(w) + 2 + (3 if w[-1] in ".,!?;:" else 0) for w in words]
    total, at, out = sum(weights) or 1, start, []
    for word, weight in zip(words, weights, strict=True):
        length = (end - start) * weight / total
        out.append((word, at, at + length))
        at += length
    return out


class MacVoice:
    """Built into macOS and free. Speaks sentence by sentence so timing errors cannot add up."""

    def speak(self, text, voice, out):
        if sys.platform != "darwin":
            raise PermanentError("macOS voices need a Mac. Choose another voice provider.")
        words: list[Word] = []
        parts, at = [], 0.0
        for i, sentence in enumerate(s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s):
            part = out.with_name(f"{out.stem}_{i}.wav")
            cmd = ["say", "-o", str(part), "--file-format=WAVE", "--data-format=LEI16@44100", "-f", "-"]
            if voice:
                cmd[1:1] = ["-v", voice]
            done = subprocess.run(cmd, input=sentence, capture_output=True, text=True, timeout=300)
            if done.returncode or not part.exists():
                raise PermanentError(f"The macOS voice failed: {done.stderr.strip() or voice}")
            length = probe(part).duration
            words += spread(sentence, at, at + max(length - 0.12, 0.1))
            at += length
            parts.append(part)
        if not parts:
            raise PermanentError("There is no text to speak.")
        inputs = [x for p in parts for x in ("-i", p)]
        chain = "".join(f"[{i}:a]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=0:a=1[a]"
        ffmpeg(*inputs, "-filter_complex", chain, "-map", "[a]", out)
        for p in parts:
            p.unlink()
        return words


class ElevenLabsVoice:
    def speak(self, text, voice, out):
        key = get_settings().elevenlabs_key
        if not key:
            raise PermanentError("Set ELEVENLABS_API_KEY to use ElevenLabs voices.")
        if not re.fullmatch(r"[A-Za-z0-9]+", voice):
            raise PermanentError("Enter an ElevenLabs voice ID in the channel settings.")
        try:
            reply = httpx.post(
                f"https://api.elevenlabs.io/v1/text-to-speech/{voice}/with-timestamps",
                headers={"xi-api-key": key},
                json={"text": text, "model_id": "eleven_multilingual_v2"},
                timeout=180,
            )
        except httpx.HTTPError as e:
            raise RetryableError(f"ElevenLabs is unreachable: {e}") from e
        if reply.status_code == 429 or reply.status_code >= 500:
            raise RetryableError(f"ElevenLabs is busy ({reply.status_code}).")
        if reply.is_error:
            raise PermanentError(f"ElevenLabs refused ({reply.status_code}): {reply.text[:200]}")
        data = reply.json()
        mp3 = out.with_suffix(".mp3")
        mp3.write_bytes(base64.b64decode(data["audio_base64"]))
        ffmpeg("-i", mp3, "-ar", 44100, "-ac", 1, out)
        mp3.unlink()
        return words_from_characters(data["alignment"])


def words_from_characters(alignment: dict) -> list[Word]:
    words: list[Word] = []
    text, start, end = "", 0.0, 0.0
    for char, a, b in zip(
        alignment["characters"],
        alignment["character_start_times_seconds"],
        alignment["character_end_times_seconds"],
        strict=True,
    ):
        if char.isspace():
            if text:
                words.append((text, start, end))
            text = ""
            continue
        if not text:
            start = a
        text, end = text + char, b
    if text:
        words.append((text, start, end))
    return words


VOICES: dict[str, type] = {"kokoro": KokoroVoice, "macos": MacVoice, "elevenlabs": ElevenLabsVoice}


def get_voice(name: str) -> Voice:
    if name not in VOICES:
        raise PermanentError(f"Unknown voice provider '{name}'.")
    return VOICES[name]()
