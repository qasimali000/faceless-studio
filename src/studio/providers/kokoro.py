"""Kokoro: a natural voice that runs on this computer, free. The model downloads once, on first use."""

from __future__ import annotations

import hashlib
import os
import re
import wave
from functools import lru_cache
from pathlib import Path

import httpx
import numpy as np

from ..domain.errors import PermanentError, RetryableError
from ..infra.settings import get_settings
from .media import ffmpeg

SOURCE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/"
FILES = {
    "kokoro-v1.0.onnx": "beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}
VOICES = {
    "af_heart": "Heart, American woman",
    "af_bella": "Bella, American woman",
    "af_nicole": "Nicole, American woman, soft",
    "af_sarah": "Sarah, American woman",
    "am_michael": "Michael, American man",
    "am_fenrir": "Fenrir, American man",
    "am_puck": "Puck, American man",
    "bf_emma": "Emma, British woman",
    "bm_george": "George, British man",
    "bm_fable": "Fable, British man",
}
SAMPLE = "Air slips through the gap, which is why falsetto sounds breathy, flute-like, and lighter in overtones."
ONES = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen"
).split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
CURRENCY = {"$": "dollar", "£": "pound", "€": "euro"}


def _download(name: str, path: Path) -> None:
    part = path.with_name(f"{name}.{os.getpid()}.part")
    digest = hashlib.sha256()
    try:
        with httpx.stream("GET", SOURCE + name, timeout=120, follow_redirects=True) as stream:
            stream.raise_for_status()
            with part.open("wb") as handle:
                for chunk in stream.iter_bytes():
                    digest.update(chunk)
                    handle.write(chunk)
        if digest.hexdigest() != FILES[name]:
            raise PermanentError(f"The downloaded voice file {name} is not the expected one.")
        part.replace(path)
    except httpx.HTTPError as e:
        raise RetryableError(f"The voice model could not be downloaded: {type(e).__name__}") from e
    finally:
        part.unlink(missing_ok=True)


@lru_cache
def _model():
    from kokoro_onnx import Kokoro

    folder = get_settings().data_dir / "models" / "kokoro"
    folder.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        if not (folder / name).exists():
            _download(name, folder / name)
    return Kokoro(*(str(folder / name) for name in FILES))


def _small(n: int) -> str:
    if n < 20:
        return ONES[n]
    return TENS[n // 10] + (f" {ONES[n % 10]}" if n % 10 else "")


def _year(n: int) -> str:
    if 2000 <= n < 2010:
        return "two thousand" + (f" and {ONES[n % 100]}" if n % 100 else "")
    end = n % 100
    return f"{_small(n // 100)} " + ("hundred" if not end else f"oh {ONES[end]}" if end < 10 else _small(end))


def spoken(words: list[str]) -> list[str]:
    """How each written word should be said. Kokoro reads '$25' and '1941' badly without this."""
    out = list(words)
    for i, word in enumerate(words):
        if money := re.fullmatch(r"(\W*?)([$£€])(\d[\d,]*)(?:\.(\d\d?))?(\W*)", word):
            before, sign, whole, cents, after = money.groups()
            unit = CURRENCY[sign] + ("" if whole == "1" and not cents else "s")
            scale = re.fullmatch(r"(thousand|million|billion|trillion)(\W*)", words[i + 1]) if words[i + 1 :] else None
            if scale:
                out[i] = f"{before}{whole}{f'.{cents}' if cents else ''}"
                out[i + 1] = f"{scale[1]} {CURRENCY[sign]}s{scale[2]}"
            else:
                out[i] = f"{before}{whole} {unit}{f' {cents}' if cents else ''}{after}"
        elif year := re.fullmatch(r"(\W*)(1[1-9]\d\d|20\d\d)(s?)(\W*)", word):
            said = _year(int(year[2]))
            if year[3]:
                said = f"{said[:-1]}ies" if said.endswith("y") else f"{said}s"
            out[i] = f"{year[1]}{said}{year[4]}"
        elif stop := re.fullmatch(r"(\W*)f/(\d+(?:\.\d+)?)(\W*)", word):
            out[i] = f"{stop[1]}f {stop[2]}{stop[3]}"
    return out


def align(words: list[str], sizes: list[int], starts: list[float], end: float) -> list[tuple[str, float, float]]:
    """Place written words on the spoken sounds. `sizes` is how many sounds each word has when said alone."""
    total, at, edges = sum(sizes) or 1, 0, []
    for size in sizes:
        edges.append(starts[min(round(at / total * len(starts)), len(starts) - 1)])
        at += size
    edges.append(end)
    return [(w, edges[i], max(edges[i + 1], edges[i])) for i, w in enumerate(words)]


class KokoroVoice:
    def speak(self, text, voice, out):
        voice = voice or "af_heart"
        if voice not in VOICES:
            raise PermanentError(f"'{voice}' is not a Kokoro voice. Choose one in the channel settings.")
        words = text.split()
        if not any(c.isalnum() for c in text):
            raise PermanentError("There is no text to speak.")
        model, say = _model(), spoken(words)
        lang = "en-gb" if voice[0] == "b" else "en-us"
        try:
            audio, rate, sounds = model.create_timed(" ".join(say), voice, lang=lang)
        except (ValueError, RuntimeError) as e:
            raise PermanentError(f"Kokoro could not read this text: {e}") from e
        raw = out.with_name(f"{out.stem}_raw.wav")
        with wave.open(str(raw), "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(rate)
            f.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
        ffmpeg("-i", raw, "-ar", 44100, "-ac", 1, out)
        raw.unlink()
        heard = [s for s in sounds if s.phoneme.strip()]
        sizes = [len(model.tokenizer.phonemize(w, lang).replace(" ", "")) for w in say]
        return align(words, sizes, [s.start for s in heard], heard[-1].end)


def sample(voice: str) -> Path:
    """A short recording for the channel settings, kept after the first time."""
    if voice not in VOICES:
        raise PermanentError("That is not a Kokoro voice.")
    path = get_settings().data_dir / "cache" / "voices" / f"{voice}.wav"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        made = path.with_name(f"{voice}_{os.getpid()}.wav")
        KokoroVoice().speak(SAMPLE, voice, made)
        made.replace(path)
    return path
