"""Free stock video sites. Each search returns a credit saying where the clip came from, or why there is none."""

from __future__ import annotations

import hashlib
import json
import logging
import random
import time
from pathlib import Path
from urllib.parse import quote, urlparse

import httpx

from ..domain.formats import SHORT, Format
from ..infra.settings import get_settings

log = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)  # it logs full addresses, and Pixabay's contain the key
CACHE_SECONDS = 24 * 3600  # Pixabay requires searches to be kept for a day


def configured() -> bool:
    return bool(get_settings().pixabay_key or get_settings().pexels_key)


def fetch(
    query: str, seconds: float, out: Path, rng: random.Random, used: set[str], fmt: Format = SHORT,
    chosen: dict | None = None,
) -> dict:  # fmt: skip
    """Try each site that has a key. `chosen` is a Pixabay clip already picked for this scene."""
    settings, reasons = get_settings(), []
    sites = ((settings.pixabay_key, from_pixabay, [chosen]), (settings.pexels_key, from_pexels, []))
    for key, source, extra in sites:
        if key:
            credit = source(query, seconds, out, rng, used, fmt, *extra)
            if credit["source"] != "none":
                return credit
            reasons.append(credit["reason"])
    return {"source": "none", "reason": " ".join(reasons) or "No stock footage site is set up."}


def _on_site(link: str, site: str) -> bool:
    parts = urlparse(link)
    host = parts.hostname or ""
    return parts.scheme == "https" and (host == site or host.endswith(f".{site}"))


def _save(link: str, out: Path) -> None:
    with httpx.stream("GET", link, timeout=120, follow_redirects=True) as stream:
        stream.raise_for_status()
        with out.open("wb") as handle:
            for chunk in stream.iter_bytes():
                handle.write(chunk)


def _search_pixabay(query: str) -> list[dict]:
    folder = get_settings().data_dir / "cache" / "pixabay"
    folder.mkdir(parents=True, exist_ok=True)
    saved = folder / f"{hashlib.sha256(query.lower().encode()).hexdigest()[:32]}.json"
    for old in folder.glob("*.json"):
        if time.time() - old.stat().st_mtime > CACHE_SECONDS:
            old.unlink(missing_ok=True)
    if saved.exists():
        return json.loads(saved.read_text())
    params = {"key": get_settings().pixabay_key, "q": query, "video_type": "film", "safesearch": "true", "per_page": 50}
    reply = httpx.get("https://pixabay.com/api/videos/", params=params, timeout=30)
    if reply.status_code == 429:  # 100 searches a minute; a long video can reach that
        wait = reply.headers.get("x-ratelimit-reset", "")
        time.sleep(min(int(wait) if wait.isdigit() else 60, 60) + 1)
        reply = httpx.get("https://pixabay.com/api/videos/", params=params, timeout=30)
    reply.raise_for_status()
    hits = reply.json()["hits"]
    saved.write_text(json.dumps(hits))
    return hits


def _pixabay_file(video: dict, fmt: Format) -> dict | None:
    """The smallest file that still looks sharp in this frame."""
    files = [
        f for f in video["videos"].values() if f.get("url") and f.get("height") and _on_site(f["url"], "pixabay.com")
    ]
    if not files:
        return None
    files.sort(key=lambda f: f["height"])
    # A sideways clip is cropped to fit. Full sharpness would then need a 4K download for every scene.
    enough = 1.0 if (files[0]["width"] > files[0]["height"]) == fmt.wide else 0.5
    sharp = [f for f in files if min(f["width"] / fmt.width, f["height"] / fmt.height) >= enough]
    return sharp[0] if sharp else files[-1]


def candidates(query: str, fmt: Format) -> list[dict]:
    """Clips Pixabay suggests for a phrase, best first. Empty if the search fails."""
    query = " ".join(query.split())[:100]
    if not query:
        return []
    try:
        return [v for v in _search_pixabay(query) if _pixabay_file(v, fmt)]
    except (httpx.HTTPError, KeyError, TypeError, ValueError, AttributeError) as e:
        log.warning("Pixabay search failed for %r: %s", query, type(e).__name__)
        return []


def describe(video: dict) -> str:
    size = video["videos"]["medium"]
    shape = "tall" if size["height"] > size["width"] else "wide"
    return f"[{shape}, {video['duration']}s] {str(video.get('tags') or 'no description')[:160]}"


def _shared_words(query: str, video: dict) -> int:
    tags = str(video.get("tags") or "").lower().replace(",", " ").replace("-", " ").split()
    return len(set(query.lower().split()) & set(tags))


def from_pixabay(
    query: str, seconds: float, out: Path, rng: random.Random, used: set[str], fmt: Format = SHORT,
    chosen: dict | None = None,
) -> dict:  # fmt: skip
    """Download the chosen clip, or the one whose description shares the most words with the search."""
    words = query.split()
    try:
        options = [(chosen, _pixabay_file(chosen, fmt))] if chosen and f"pixabay:{chosen['id']}" not in used else []
        for count in dict.fromkeys((len(words), min(len(words), 2))):
            if options:
                break
            phrase = " ".join(words[:count])[:100]
            for video in _search_pixabay(phrase):
                file = _pixabay_file(video, fmt)
                if file and f"pixabay:{video['id']}" not in used and _shared_words(phrase, video):
                    options.append((video, file))
        if not options:
            return {"source": "none", "reason": f"Pixabay has no unused clip for '{query}'."}
        most = max(_shared_words(query, v) for v, _ in options)
        best = [o for o in options if _shared_words(query, o[0]) == most]
        best = [o for o in best if (o[1]["width"] > o[1]["height"]) == fmt.wide] or best
        video, file = rng.choice(([o for o in best if o[0]["duration"] >= seconds] or best)[:6])
        _save(file["url"], out)
        used.add(f"pixabay:{video['id']}")
        page, creator = video.get("pageURL") or "", str(video.get("user") or "Unknown")
        return {
            "source": "pixabay",
            "id": video["id"],
            "url": page if _on_site(page, "pixabay.com") else f"https://pixabay.com/videos/id-{video['id']}/",
            "creator": creator,
            "creator_url": f"https://pixabay.com/users/{quote(creator, safe='')}-{int(video['user_id'])}/"
            if video.get("user_id")
            else "",
            "downloaded_at": time.time(),
        }
    except httpx.HTTPStatusError as e:
        reasons = {400: "Pixabay refused the key or the search.", 429: "Pixabay's request limit was hit."}
        reason = reasons.get(e.response.status_code, "Pixabay had a problem.")
        log.warning("Pixabay answered %s for %r", e.response.status_code, query)
    except (httpx.HTTPError, KeyError, TypeError, ValueError, AttributeError) as e:
        reason = "Pixabay could not be reached."
        log.warning("Pixabay failed for %r: %s", query, type(e).__name__)
    return {"source": "none", "reason": reason}


def from_pexels(query: str, seconds: float, out: Path, rng: random.Random, used: set[str], fmt: Format = SHORT) -> dict:
    """Download a matching clip. Returns where it came from, or why there is none."""
    key = get_settings().pexels_key
    if not key:
        return {"source": "none", "reason": "Pexels is not set up."}
    try:
        reply = httpx.get(
            "https://api.pexels.com/videos/search",
            headers={"Authorization": key},
            params={"query": query, "orientation": "landscape" if fmt.wide else "portrait", "per_page": 15},
            timeout=30,
        )
        reply.raise_for_status()
        options = []
        for video in reply.json()["videos"]:
            files = [f for f in video["video_files"] if f["file_type"] == "video/mp4" and f.get("height")]
            files = [f for f in files if _on_site(f["link"], "pexels.com")]
            if files and f"pexels:{video['id']}" not in used:
                options.append((video, min(files, key=lambda f: abs(f["height"] - fmt.height))))
        if not options:
            return {"source": "none", "reason": f"Pexels has no unused clip for '{query}'."}
        long_enough = [o for o in options if o[0]["duration"] >= seconds]
        video, best = rng.choice((long_enough or options)[:6])
        _save(best["link"], out)
        used.add(f"pexels:{video['id']}")
        page, creator = video.get("url") or "", video.get("user") or {}
        profile = creator.get("url") or ""
        return {
            "source": "pexels",
            "id": video["id"],
            "url": page if _on_site(page, "pexels.com") else f"https://www.pexels.com/video/{video['id']}/",
            "creator": str(creator.get("name") or "Unknown"),
            "creator_url": profile if _on_site(profile, "pexels.com") else "",
            "downloaded_at": time.time(),
        }
    except httpx.HTTPStatusError as e:
        reasons = {
            401: "Pexels refused the key.",
            403: "Pexels refused the key.",
            429: "Pexels' request limit was hit.",
        }
        reason = reasons.get(e.response.status_code, "Pexels had a problem.")
        log.warning("Pexels answered %s for %r", e.response.status_code, query)
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as e:
        reason = "Pexels could not be reached."
        log.warning("Pexels failed for %r: %s", query, type(e).__name__)
    return {"source": "none", "reason": reason}
