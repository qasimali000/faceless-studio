"""Runtime configuration. Everything comes from the environment or .env."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[3]


def _env(name: str, default: str = ""):
    return field(default_factory=lambda: os.environ.get(name, "").strip() or default)


def _int(name: str, default: int):
    return field(default_factory=lambda: int(os.environ.get(name, "").strip() or default))


@dataclass(frozen=True)
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("STUDIO_DATA_DIR") or ROOT / "data").resolve())
    database_url: str = _env("STUDIO_DATABASE_URL")
    port: int = _int("STUDIO_PORT", 8787)
    cpu_workers: int = _int("STUDIO_CPU_WORKERS", 1)
    io_workers: int = _int("STUDIO_IO_WORKERS", 2)
    claude_model: str = _env("STUDIO_CLAUDE_MODEL", "claude-opus-5-5")
    claude_plan_model: str = _env("STUDIO_CLAUDE_PLAN_MODEL", "claude-sonnet-5-6")
    gemini_key: str = _env("GEMINI_API_KEY")
    gemini_model: str = _env("STUDIO_GEMINI_MODEL", "gemini-3.8-flash")
    llm: str = _env("STUDIO_LLM", "auto")  # auto, gemini, claude-plan, claude or demo
    elevenlabs_key: str = _env("ELEVENLABS_API_KEY")
    pixabay_key: str = _env("PIXABAY_API_KEY")
    pexels_key: str = _env("PEXELS_API_KEY")
    youtube_client_id: str = _env("YOUTUBE_CLIENT_ID")
    youtube_client_secret: str = _env("YOUTUBE_CLIENT_SECRET")
    meta_app_id: str = _env("META_APP_ID")
    meta_app_secret: str = _env("META_APP_SECRET")
    graph_version: str = _env("META_GRAPH_VERSION", "v25.0")
    whisper_model: str = _env("STUDIO_WHISPER_MODEL", "base")
    youtube_daily_cap: int = _int("STUDIO_YOUTUBE_DAILY_CAP", 90)
    instagram_daily_cap: int = _int("STUDIO_INSTAGRAM_DAILY_CAP", 50)
    late_grace_hours: int = _int("STUDIO_LATE_GRACE_HOURS", 6)

    @property
    def db_url(self) -> str:
        return self.database_url or f"sqlite:///{self.data_dir / 'studio.db'}"

    @property
    def base_url(self) -> str:
        return f"http://localhost:{self.port}"

    def video_dir(self, video_id: int) -> Path:
        path = self.data_dir / "videos" / str(video_id)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def library_dir(self, channel_id: int) -> Path:
        return self.data_dir / "library" / str(channel_id)


@lru_cache
def get_settings() -> Settings:
    load_dotenv(ROOT / ".env")
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        if not os.environ.get(name, "x"):
            del os.environ[name]  # a blank line in .env would otherwise override `ant auth login`
    settings = Settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    return settings
