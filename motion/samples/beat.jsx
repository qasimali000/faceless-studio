// librosa sample: the closing card moves with the music it was measured from.
import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";

const CARDS = [
  { beat: 0, big: "Read it.", small: "Open the skill's file yourself", bg: "#ff5a36", ink: "#fff6e9", bar: "#ffb199" },
  { beat: 3, big: "Scan it.", small: "Use a skill scanner first", bg: "#1238ff", ink: "#ffffff", bar: "#8fa4ff" },
  { beat: 6, big: "Limit it.", small: "Give it only what it needs", bg: "#00a86b", ink: "#ffffff", bar: "#8be8c6" },
  { beat: 9, big: "Then\ninstall it.", small: "Save this for later", bg: "#ffd23f", ink: "#15110a", bar: "#ff5a36" },
];

/** `bars`: loudness of 16 pitch bands for every frame, 0 to 1. `beats`: the frames the beats fall on. */
export const Beat = ({ bars = [], beats = [] }) => {
  const frame = useCurrentFrame();
  const n = beats.filter((b) => b <= frame).length - 1;
  const since = frame - (beats[Math.max(0, n)] ?? 0);
  const kick = Math.exp(-since / 3.2);
  const card = CARDS.filter((c) => c.beat <= Math.max(0, n)).at(-1);
  const row = bars[Math.min(frame, bars.length - 1)] ?? [];
  const wipe = Math.min(1, (frame - (beats[card.beat] ?? 0)) / 5);
  const before = CARDS[Math.max(0, CARDS.indexOf(card) - 1)];
  return (
    <AbsoluteFill style={{ background: before.bg, overflow: "hidden", fontFamily: "'Avenir Next', sans-serif", fontWeight: 800 }}>
      <AbsoluteFill style={{ background: card.bg, clipPath: `circle(${wipe * 125}% at 50% 45%)` }} />
      <div style={{ position: "absolute", left: 60, right: 60, bottom: 0, height: 900, display: "flex", alignItems: "flex-end", gap: 14 }}>
        {row.map((v, i) => <div key={i} style={{ flex: 1, height: 60 + v * 760, background: card.bar, borderRadius: "14px 14px 0 0" }} />)}
      </div>
      <div style={{ position: "absolute", top: 430, width: 1080, textAlign: "center", color: card.ink, transform: `scale(${1 + kick * 0.09}) rotate(${(n % 2 ? 1 : -1) * kick * 1.6}deg)` }}>
        <div style={{ fontSize: 188, lineHeight: 1, letterSpacing: "-0.04em", whiteSpace: "pre-line" }}>{card.big}</div>
        <div style={{ fontSize: 58, marginTop: 44, fontWeight: 700 }}>{card.small}</div>
      </div>
    </AbsoluteFill>
  );
};
