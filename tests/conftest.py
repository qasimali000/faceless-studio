import pytest

from studio.infra import crypto, db, settings
from studio.providers import claude_plan, llm, research


@pytest.fixture(autouse=True)
def studio(tmp_path, monkeypatch):
    """Every test gets its own empty studio, with no keys and no network."""
    for name in ("ANTHROPIC", "ELEVENLABS", "GEMINI", "PIXABAY", "PEXELS"):
        monkeypatch.setenv(f"{name}_API_KEY", "")
    monkeypatch.setenv("STUDIO_DATABASE_URL", "")
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("STUDIO_LLM", "demo")
    monkeypatch.setenv("YOUTUBE_CLIENT_ID", "id")
    monkeypatch.setenv("YOUTUBE_CLIENT_SECRET", "secret")
    monkeypatch.setattr(claude_plan, "available", lambda: False)
    monkeypatch.setattr(research, "background", lambda topic, subject="": [])
    caches = (settings.get_settings, crypto._box, llm.get_writer)
    db.reset()
    for c in caches:
        c.cache_clear()
    yield settings.get_settings()
    db.reset()
    for c in caches:
        c.cache_clear()
