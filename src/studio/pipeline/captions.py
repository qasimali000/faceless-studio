"""Draws captions and headers as transparent images. Works with any ffmpeg build."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from ..domain.formats import SHORT, Format
from ..providers.voice import Word

FONTS = (
    "/System/Library/Fonts/Supplemental/Arial Black.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "C:/Windows/Fonts/ariblk.ttf",
)
WIDE = ("/System/Library/Fonts/Supplemental/Arial Unicode.ttf", *FONTS)


@lru_cache(maxsize=64)
def _font(size: int, latin: bool) -> ImageFont.FreeTypeFont:
    for path in FONTS if latin else WIDE:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


def group(words: list[Word], max_words: int = 3, max_chars: int = 18) -> list[list[Word]]:
    groups: list[list[Word]] = []
    for word in words:
        last = groups[-1] if groups else None
        if (
            last is None
            or len(last) >= max_words
            or sum(len(w[0]) + 1 for w in last) + len(word[0]) > max_chars
            or last[-1][0][-1] in ".!?"
            or word[1] - last[-1][2] > 0.6
        ):
            groups.append([word])
        else:
            last.append(word)
    return groups


def _rows(words: list[str], font, limit: int) -> list[list[int]]:
    rows: list[list[int]] = [[]]
    for i in range(len(words)):
        trial = " ".join(words[j] for j in [*rows[-1], i])
        if rows[-1] and font.getlength(trial) > limit:
            rows.append([i])
        else:
            rows[-1].append(i)
    return rows


def _fit(words: list[str], size: int, max_rows: int, limit: int):
    latin = all(ord(c) < 0x250 or 0x2010 <= ord(c) <= 0x2040 for w in words for c in w)
    while True:
        font = _font(size, latin)
        rows = _rows(words, font, limit)
        widest = max(font.getlength(" ".join(words[i] for i in row)) for row in rows)
        if size <= 30 or (len(rows) <= max_rows and widest <= limit):
            return font, rows, size
        size -= 6


def draw_caption(words: list[str], active: int, accent: str, out: Path, fmt: Format = SHORT) -> None:
    words = [w.upper().strip(",;:") for w in words]
    font, rows, size = _fit(words, fmt.caption_size, 2, fmt.width - fmt.margin)
    image = Image.new("RGBA", (fmt.width, fmt.caption_h))
    pen = ImageDraw.Draw(image)
    y = (fmt.caption_h - len(rows) * size * 1.2) / 2
    for row in rows:
        x = (fmt.width - font.getlength(" ".join(words[i] for i in row))) / 2
        for i in row:
            color = accent if i == active else "white"
            pen.text((x, y), words[i], font=font, fill=color, stroke_width=round(size * 0.094), stroke_fill="black")
            x += font.getlength(words[i] + " ")
        y += size * 1.2
    image.save(out, compress_level=1)


@lru_cache(maxsize=8)
def _mono(size: int) -> ImageFont.FreeTypeFont:
    for path in ("/System/Library/Fonts/Menlo.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"):
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return _font(size, True)


def draw_pill(words: list[str], active: int, accent: str, out: Path, fmt: Format = SHORT) -> None:
    """A small one-line caption on a dark box, so it does not cover the page being shown."""
    size = 54
    while size > 28 and _mono(size).getlength(" ".join(words)) > fmt.width - fmt.margin:
        size -= 4
    font = _mono(size)
    image = Image.new("RGBA", (fmt.width, fmt.caption_h))
    pen = ImageDraw.Draw(image)
    width, middle = font.getlength(" ".join(words)), fmt.caption_h / 2
    x = (fmt.width - width) / 2
    pen.rounded_rectangle((x - 28, middle - size, x + width + 28, middle + size), 20, fill=(17, 20, 28, 225))
    for i, word in enumerate(words):
        pen.text((x, middle - size * 0.6), word, font=font, fill=accent if i == active else "white")
        x += font.getlength(word + " ")
    image.save(out, compress_level=1)


def draw_header(text: str, out: Path, fmt: Format = SHORT) -> None:
    words = text.split()
    font, rows, size = _fit(words, fmt.header_size, 3 if not fmt.wide else 2, fmt.width - fmt.margin)
    image = Image.new("RGBA", (fmt.width, fmt.header_h))
    pen = ImageDraw.Draw(image)
    line, pad = size * 1.3, 34
    width = max(font.getlength(" ".join(words[i] for i in row)) for row in rows)
    height = len(rows) * line + pad * 1.4
    top = (fmt.header_h - height) / 2
    left, right = (fmt.width - width) / 2 - pad, (fmt.width + width) / 2 + pad
    pen.rounded_rectangle((left, top, right, top + height), 22, fill="white")
    y = top + pad * 0.6
    for row in rows:
        label = " ".join(words[i] for i in row)
        pen.text(((fmt.width - font.getlength(label)) / 2, y), label, font=font, fill="#111111")
        y += line
    image.save(out, compress_level=1)


def write_track(items: list[tuple[float, float, Path]], blank: Path, total: float, out: Path) -> Path:
    """An ffmpeg concat list that shows each image during its time span and nothing in between."""
    lines, at = ["ffconcat version 1.0"], 0.0

    def show(image: Path, seconds: float) -> None:
        lines.extend((f"file '{image.name}'", f"duration {seconds:.4f}"))

    for start, end, image in items:
        start, end = max(start, at), min(end, total)
        if end - start < 0.02:
            continue
        if start - at > 0.001:
            show(blank, start - at)
        show(image, end - start)
        at = end
    show(blank, max(total - at, 0.05))
    lines.append(f"file '{blank.name}'")
    out.write_text("\n".join(lines))
    return out


def caption_track(
    words: list[Word], accent: str, total: float, folder: Path, fmt: Format = SHORT, pill: bool = False
) -> Path:
    blank = folder / "cap_blank.png"
    Image.new("RGBA", (fmt.width, fmt.caption_h)).save(blank)
    items, n = [], 0
    for chunk in group(words, fmt.caption_words, fmt.caption_chars):
        texts = [w[0] for w in chunk]
        for i, (_, start, end) in enumerate(chunk):
            image = folder / f"cap_{n:04d}.png"
            (draw_pill if pill else draw_caption)(texts, i, accent, image, fmt)
            items.append((start, chunk[i + 1][1] if i + 1 < len(chunk) else end + 0.12, image))
            n += 1
    return write_track(items, blank, total, folder / "captions.txt")


def header_track(headers: list[tuple[float, float, str]], total: float, folder: Path, fmt: Format = SHORT) -> Path:
    blank = folder / "head_blank.png"
    Image.new("RGBA", (fmt.width, fmt.header_h)).save(blank)
    items = []
    for n, (start, end, text) in enumerate(h for h in headers if h[2].strip()):
        image = folder / f"head_{n:03d}.png"
        draw_header(text, image, fmt)
        items.append((start, end, image))
    return write_track(items, blank, total, folder / "headers.txt")
