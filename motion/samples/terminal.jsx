// Video Shotcraft sample, from its terminal-3d shot card (Apache-2.0), re-staged for vertical video.
import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";
import { Terminal3D } from "./shotcraft/Terminal3D.tsx";

const STEPS = [[0, "It looks harmless.", "#f2f7e4"], [92, "Now read the file.", "#ff6b6b"], [178, "So scan it first.", "#c8ff4d"]];

export const Terminals = () => {
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill>
      <AbsoluteFill style={{ filter: "brightness(1.45)" }}><Terminal3D /></AbsoluteFill>
      {STEPS.map(([from, text, color], i) => {
        const to = STEPS[i + 1]?.[0] ?? 9999;
        if (frame < from || frame >= to) return null;
        const k = interpolate(frame - from, [0, 9], [0, 1], { extrapolateRight: "clamp" });
        return (
          <div key={text} style={{ position: "absolute", top: 230, width: 1080, textAlign: "center", color, fontFamily: "'Avenir Next', sans-serif",
            fontWeight: 800, fontSize: 96, letterSpacing: "-0.02em", opacity: k, transform: `translateY(${(1 - k) * 40}px)` }}>{text}</div>
        );
      })}
      <div style={{ position: "absolute", bottom: 330, width: 1080, textAlign: "center", color: "rgba(242,247,228,0.5)", fontFamily: "Menlo, monospace",
        fontSize: 30 }}>made-up example</div>
    </AbsoluteFill>
  );
};
