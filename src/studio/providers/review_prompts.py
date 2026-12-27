"""Second looks at finished work: are the facts right, and do the pictures look right?"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field


class Claim(BaseModel):
    place: Literal["scene", "title", "description", "reply", "hook"]
    scene: int = Field(description="The number of the scene or hook, or 0 for anything else.")
    claim: str = Field(description="The claim, in under 25 words.")
    verdict: Literal["confirmed", "unconfirmed", "wrong"]
    url: str = Field(description="The page that confirms or contradicts it, or empty.")
    note: str = Field(description="If not confirmed: what the evidence says instead, in one short sentence.")


class SceneFix(BaseModel):
    scene: int
    narration: str
    on_screen: str


class FactCheck(BaseModel):
    claims: list[Claim]
    scenes: list[SceneFix] = Field(description="Corrected scenes. Only scenes with a claim that is not confirmed.")
    title: str = Field(description="The corrected title, or empty if it is fine.")
    description: str = Field(description="The corrected description, or empty if it is fine.")
    reply: str = Field(description="The corrected reply, or empty if it is fine.")


class FrameProblem(BaseModel):
    frame: int
    problem: str = Field(description="What a viewer would see, in under 20 words.")


class PictureCheck(BaseModel):
    problems: list[FrameProblem]
    cover: int = Field(description="The number of the frame that makes the best cover.")
    why: str = Field(description="Why that one, in under 15 words.")


class ReviewPrompts:
    """Mixed into every real writer. Subclasses provide `_ask` and say whether they can search the web."""

    reviews = True
    web = False

    def _ask(self, prompt, shape, web=False, images=()):
        raise NotImplementedError

    def check_facts(self, title, description, reply, scenes, sources, facts, today, hooks, fix) -> FactCheck:
        spoken = "\n".join(f"{i}. {text} [on screen: {shown}]" for i, text, shown in scenes)
        prompt = (
            "You are the fact checker, not the writer. Someone else wrote this video script and may have made "
            f"mistakes. Today is {today}.\n\n<script>\nTitle: {title}\n{spoken}\nDescription: {description}\n"
            f"Reply sent to commenters: {reply or 'none'}\n</script>\n\n"
        )
        if hooks:
            listed = "\n".join(f"Hook {i}. {text} [on screen: {shown}]" for i, text, shown in hooks)
            prompt += (
                f"<hooks>\n{listed}\n</hooks>\nThese are alternatives to scene 1. Judge their claims too, with place "
                "`hook`, including anything they promise that the script does not deliver. Never correct them.\n\n"
            )
        if sources:
            prompt += "<sources>\n" + "\n".join(f"{x['title']}: {x['url']}" for x in sources) + "\n</sources>\n\n"
        if facts:
            prompt += "<background>\n" + "\n\n".join(x["text"] for x in facts) + "\n</background>\n\n"
        prompt += (
            "List every claim a viewer could look up: figures, dates, names, firsts and records, causes, who said or "
            "did what. Ignore opinions, questions, comparisons that are clearly illustrations, and requests to the "
            "viewer. Judge each one: confirmed (a page you read says so), wrong (a page you read says otherwise), or "
            "unconfirmed (you found nothing solid, or the script says it more strongly than the evidence does). "
        )
        prompt += (
            "Read the sources first, then search for whatever they do not settle. Never confirm from memory. "
            if self.web
            else "You cannot search, so confirm only what the background supports. "
        )
        if fix:
            prompt += (
                "\n\nThen correct only the parts that hold a wrong or unconfirmed claim. Replace the claim with what "
                "the evidence says, soften it, or drop it. Keep the length, the tone and everything else as it is. "
                "Keep any word viewers are asked to comment. Leave a part out if all its claims are confirmed."
            )
        else:
            prompt += "\n\nDo not correct anything: leave `scenes`, `title`, `description` and `reply` empty."
        return self._ask(prompt, FactCheck, **({"web": True} if self.web else {}))

    def check_pictures(self, title: str, frames: list[tuple[int, str]], images: list[Path]) -> PictureCheck:
        listed = "\n".join(f"Frame {n}: {said or 'no narration'}" for n, said in frames)
        return self._ask(
            f"These are {len(images)} frames from a finished video called '{title}', in order. This is what is being "
            f"said around each one:\n\n<frames>\n{listed}\n</frames>\n\n"
            "Report only faults an ordinary viewer would notice: text cut off, overlapping or unreadable, a misspelled "
            "word, an empty or broken picture, a leftover watermark, or a picture that clearly contradicts the words. "
            "The captions show a few words at a time with one highlighted: that is intended, and so is a caption that "
            "is only part of a sentence. In animations, cards and lines appear one by one as they are spoken, so a "
            "space still waiting for the next one is not a fault. Matters of taste are not faults. Report nothing if "
            "nothing is wrong.\n\n"
            "Also choose the frame that makes the best cover: someone sees it small in a grid, with no sound, and "
            "should want to tap. Prefer a clear, complete, striking picture that shows what the video is about. "
            "Never choose a frame with a fault.",
            PictureCheck,
            images=images,
        )
