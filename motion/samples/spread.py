"""Manim sample: one bad skill reaches everything the agent is connected to."""

import math

from manim import (
    BOLD,
    DOWN,
    ORIGIN,
    UP,
    Circle,
    Create,
    Dot,
    FadeIn,
    FadeOut,
    Flash,
    GrowFromCenter,
    LaggedStart,
    Line,
    MoveAlongPath,
    RoundedRectangle,
    Scene,
    Text,
    VGroup,
    config,
    rate_functions,
)

config.pixel_width, config.pixel_height = 1080, 1920
config.frame_width, config.frame_height = 9, 16
config.frame_rate = 30
config.background_color = "#0b1020"

BEAT = 60 / 123
INK, SOFT, CALM, BAD = "#f4f6ff", "#7f8bb8", "#4cc9f0", "#ff4d5e"
FONT = "Avenir Next"


def label(text, size, color=INK):
    return Text(text, font=FONT, weight=BOLD, font_size=size, color=color)


class Spread(Scene):
    def construct(self):
        title = (
            VGroup(label("One bad skill", 62), label("reaches everything", 58, BAD))
            .arrange(DOWN, buff=0.18)
            .move_to(UP * 5.4)
        )
        hub = Circle(1.0, color=CALM, fill_color="#12304a", fill_opacity=1, stroke_width=8)
        hub_text = label("AI AGENT", 25)
        names = ["Email", "Files", "Passwords", "Calendar", "Browser", "Chats"]
        apps, spokes, dots, links = VGroup(), VGroup(), VGroup(), VGroup()
        for i, name in enumerate(names):
            a = math.pi / 2 + i * math.tau / 6 + math.pi / 6
            at = [2.75 * math.cos(a), 2.75 * math.sin(a), 0]
            box = RoundedRectangle(
                corner_radius=0.2,
                width=1.95,
                height=0.8,
                color=CALM,
                fill_color="#12304a",
                fill_opacity=1,
                stroke_width=5,
            )
            apps.add(VGroup(box, label(name, 25)).move_to(at))
            spokes.add(Line(ORIGIN, at, color=SOFT, stroke_width=5))
            for j in (-1, 0, 1):
                b = a + j * 0.3
                far = [4.05 * math.cos(b), 4.45 * math.sin(b), 0]
                dots.add(Dot(far, radius=0.11, color=SOFT))
                links.add(Line(at, far, color=SOFT, stroke_width=2.5, stroke_opacity=0.6))
        spokes.set_z_index(-2)
        links.set_z_index(-3)
        apps.set_z_index(2)
        hub.set_z_index(2)
        hub_text.set_z_index(3)
        web = VGroup(links, spokes, dots, apps, hub, hub_text).shift(DOWN * 0.6)

        self.play(
            GrowFromCenter(hub),
            FadeIn(hub_text),
            FadeIn(title[0], shift=UP * 0.3),
            LaggedStart(*[Create(s) for s in spokes], lag_ratio=0.08),
            run_time=BEAT * 2,
        )
        self.play(
            LaggedStart(*[GrowFromCenter(a) for a in apps], lag_ratio=0.1),
            LaggedStart(*[Create(x) for x in links], lag_ratio=0.02),
            FadeIn(dots),
            run_time=BEAT * 2,
        )

        skill = VGroup(
            RoundedRectangle(
                corner_radius=0.2,
                width=2.5,
                height=0.85,
                color=BAD,
                fill_color="#4a0f1c",
                fill_opacity=1,
                stroke_width=6,
            ),
            label("FREE SKILL", 28),
        ).move_to(DOWN * 7.2)
        entry = Line(skill.get_center(), hub.get_center())
        self.play(FadeIn(skill, shift=UP), run_time=BEAT * 0.6)
        self.play(MoveAlongPath(skill, entry), run_time=BEAT * 1.4, rate_func=rate_functions.ease_in_cubic)
        self.remove(skill)

        self.play(
            hub.animate.set_stroke(BAD).set_fill("#4a0f1c"),
            Flash(hub, color=BAD, flash_radius=1.5, line_length=0.5, line_stroke_width=8),
            FadeIn(title[1], scale=1.3),
            run_time=BEAT,
        )
        pulses = [Dot(color=BAD, radius=0.17).move_to(hub.get_center()) for _ in apps]
        self.play(
            *[MoveAlongPath(p, s) for p, s in zip(pulses, spokes, strict=True)],
            *[s.animate.set_stroke(BAD, 8) for s in spokes],
            run_time=BEAT,
        )
        self.play(
            *[a[0].animate.set_stroke(BAD).set_fill("#4a0f1c") for a in apps],
            *[FadeOut(p) for p in pulses],
            *[x.animate.set_stroke(BAD, 4, 1) for x in links],
            run_time=BEAT * 0.7,
        )
        self.play(*[d.animate.set_color(BAD).scale(1.7) for d in dots], run_time=BEAT * 0.3)
        self.play(web.animate.scale(1.05), run_time=BEAT * 1.5, rate_func=rate_functions.there_and_back)
        self.wait(BEAT * 2)
