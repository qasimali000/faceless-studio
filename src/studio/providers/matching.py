"""Choosing stock clips that suit the words. Pixabay's own search is loose, so the AI reads what each clip shows."""

from __future__ import annotations

import logging

from ..domain.errors import StudioError
from ..domain.formats import Format
from ..infra.settings import get_settings
from . import llm, stock

log = logging.getLogger(__name__)


def choose(title: str, scenes: list[dict], fmt: Format) -> dict[int, dict]:
    """The clip for each scene, by position. Scenes left out had no good match."""
    writer = llm.get_writer()
    if not get_settings().pixabay_key or writer.name == "demo":
        return {}
    per_scene = 8 if len(scenes) > 25 else 14
    pool: dict[int, dict] = {}
    chosen: dict[int, dict] = {}
    searches = {i: scene.get("visual_query", "") for i, scene in enumerate(scenes)}
    try:
        for last in (False, True):
            for query in searches.values():
                pool.update({v["id"]: v for v in stock.candidates(query, fmt)[:per_scene]})
            taken = {v["id"] for v in chosen.values()}
            offer = [v for id_, v in pool.items() if id_ not in taken]
            waiting = [(i, scenes[i]["narration"]) for i in searches]
            if not offer or not waiting:
                break
            clips = [(n, stock.describe(v)) for n, v in enumerate(offer, 1)]
            searches = {}
            wanted = {i for i, _ in waiting}
            for pick in writer.footage(title, waiting, clips, fmt.name, last).picks:
                i = pick.scene - 1
                if i not in wanted:
                    continue
                if 1 <= pick.clip <= len(offer) and offer[pick.clip - 1]["id"] not in taken:
                    chosen[i] = offer[pick.clip - 1]
                    taken.add(chosen[i]["id"])
                    searches.pop(i, None)
                elif i not in chosen:
                    searches[i] = pick.search
    except StudioError as e:  # a plainer match is better than no video
        log.warning("The AI could not choose footage: %s", e)
    return chosen
