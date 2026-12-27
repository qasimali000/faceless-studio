"""Render every tool's sample and cut them to the beat.

Usage: vendor/pytools/bin/python motion/samples/build.py [xray terminal physics spread pixel beat]
Naming clips renders only those; the reel is put together from whatever is in data/samples.
"""

import json
import subprocess
import sys
from pathlib import Path

import librosa
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
VENDOR, OUT = ROOT / "vendor", ROOT / "data" / "samples"
WORK = OUT / "work"
SONG = VENDOR / "video-shotcraft/assets/audio/bgm/house-vibez.mp3"
FPS = 30
CLIPS = [
    ("xray", 12, "Lemo-Opuscar"),
    ("terminal", 16, "Video Shotcraft"),
    ("physics", 12, "React Three Rapier"),
    ("spread", 12, "Manim"),
    ("pixel", 12, "PixelFX"),
    ("beat", 14, "librosa"),
]


def run(*args, cwd=ROOT):
    subprocess.run([str(a) for a in args], cwd=cwd, check=True)


def listen():
    """The beats from the first full bar on, and how loud each pitch band is over time."""
    y, sr = librosa.load(SONG, sr=22050, mono=True)
    _, beats = librosa.beat.beat_track(y=y, sr=sr, units="time")
    beats = beats[beats > 5.9]
    mel = librosa.power_to_db(
        librosa.feature.melspectrogram(y=y, sr=sr, n_mels=16, hop_length=256, fmax=8000), ref=np.max
    )
    low, high = np.percentile(mel, 35, axis=1, keepdims=True), np.percentile(mel, 99, axis=1, keepdims=True)
    return beats, np.clip((mel - low) / (high - low), 0, 1), sr / 256


def remotion(name, props, **options):
    job = WORK / f"{name}.json"
    job.write_text(
        json.dumps(
            {
                "entry": "./samples/index.jsx",
                **options,
                "scenes": [{"out": str(OUT / f"{name}.mp4"), "composition": name, **props}],
            }
        )
    )
    run("node", "render.mjs", job, cwd=ROOT / "motion")


def render(name, beats, bands, rate, start):
    if name == "xray":
        run(
            "node",
            "core/render/video.mjs",
            HERE / "xray",
            "--fps",
            FPS,
            "--size",
            "1080x1920",
            "--out",
            OUT / "xray.mp4",
            cwd=VENDOR / "lemo-opuscar",
        )
    elif name == "spread":
        run(
            VENDOR / "pytools/bin/manim",
            "render",
            "--media_dir",
            WORK / "manim",
            "-o",
            "spread.mp4",
            HERE / "spread.py",
            "Spread",
        )
        made = max((WORK / "manim").rglob("spread.mp4"), key=lambda p: p.stat().st_mtime)
        made.replace(OUT / "spread.mp4")
    elif name == "pixel":
        run("node", HERE / "pixel.mjs", OUT / "pixel.mp4")
    elif name == "physics":  # the simulation only runs forwards, so one browser tab draws every frame in order
        remotion("physics", {}, gl="angle", concurrency=1)
    elif name == "beat":
        t0 = beats[start]
        frames = [bands[:, min(int((t0 + f / FPS) * rate), bands.shape[1] - 1)].round(3).tolist() for f in range(210)]
        remotion("beat", {"bars": frames, "beats": [round((b - t0) * FPS) for b in beats[start : start + 14]]})
    else:
        remotion(name, {})


def tag(name, tool):
    """A small label saying which tool made the clip."""
    path = WORK / f"{name}.png"
    image = Image.new("RGBA", (1080, 1920))
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 30)
    text = f"made with {tool}"
    w = draw.textlength(text, font=font)
    draw.rounded_rectangle((540 - w / 2 - 26, 54, 540 + w / 2 + 26, 110), 28, fill=(0, 0, 0, 150))
    draw.text((540, 82), text, font=font, fill=(255, 255, 255, 235), anchor="mm")
    image.save(path)
    return path


def assemble(beats):
    marks = [0]
    for _, count, _ in CLIPS:
        marks.append(marks[-1] + count)
    at = [round((beats[m] - beats[0]) * FPS) for m in marks]
    inputs, chain = [], []
    for i, (name, _, tool) in enumerate(CLIPS):
        inputs += ["-i", OUT / f"{name}.mp4", "-i", tag(name, tool)]
        frames = at[i + 1] - at[i]
        chain.append(
            f"[{2 * i}:v]fps={FPS},tpad=stop_mode=clone:stop_duration=2,trim=end_frame={frames},"
            f"setpts=PTS-STARTPTS[c{i}];"
            f"[c{i}][{2 * i + 1}:v]overlay=format=auto,format=yuv420p,setsar=1[v{i}]"
        )
    length = at[-1] / FPS
    joined = "".join(f"[v{i}]" for i in range(len(CLIPS)))
    chain.append(f"{joined}concat=n={len(CLIPS)}:v=1[v]")
    chain.append(
        f"[{2 * len(CLIPS)}:a]atrim=start={beats[0]:.4f}:duration={length:.4f},asetpts=PTS-STARTPTS,afade=t=in:d=0.02,"
        f"afade=t=out:st={length - 0.9:.3f}:d=0.9,loudnorm=I=-14:TP=-1.2[a]"
    )
    run(
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        *inputs,
        "-i",
        SONG,
        "-filter_complex",
        ";".join(chain),
        "-map",
        "[v]",
        "-map",
        "[a]",
        "-c:v",
        "libx264",
        "-crf",
        "19",
        "-preset",
        "medium",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-movflags",
        "+faststart",
        OUT / "toolbox-reel.mp4",
    )
    print("cuts at frames", at)


def main():
    known = [c[0] for c in CLIPS]
    wanted = sys.argv[1:] or known
    if unknown := set(wanted) - set(known):
        sys.exit(f"Unknown clip: {', '.join(sorted(unknown))}. Choose from {', '.join(known)}.")
    WORK.mkdir(parents=True, exist_ok=True)
    beats, bands, rate = listen()
    for i, (name, _, _) in enumerate(CLIPS):
        if name in wanted:
            render(name, beats, bands, rate, sum(c[1] for c in CLIPS[:i]))
            print("rendered", name, flush=True)
    if all((OUT / f"{n}.mp4").exists() for n in known):
        assemble(beats)


if __name__ == "__main__":
    main()
