import React from "react";
import { Img, interpolate } from "remotion";
import { useEase, useSpring, useTime } from "./kit.jsx";

const W = 1000, H = 920, SCALE = W / 920, IMAGE_H = 1000 * SCALE;  // 920x1000 is the piece of page sent in
const clamp = (v, lo, hi) => Math.min(Math.max(v, lo), hi);

/** A browser window on the real page: it settles, zooms toward the passage, marks it and points at it. */
export const Proof = ({ board }) => {
  const { t, seconds } = useTime();
  const open = useSpring(0);
  const zoom = useEase(0.5, 1.3);
  const mark = useEase(0.9, Math.min(1.6, seconds / 2));
  const boxes = board.boxes.map(([x, y, w, h]) => [x * SCALE, y * SCALE, w * SCALE, h * SCALE]);
  const left = Math.min(...boxes.map((b) => b[0])), right = Math.max(...boxes.map((b) => b[0] + b[2]));
  const cy = (boxes[0][1] + boxes.at(-1)[1] + boxes.at(-1)[3]) / 2;
  // Zoom only as far as the passage still fits across the window.
  const most = clamp((W - 40) / (right - left), 1, 1.3);
  const z = 1 + (most - 1) * zoom + 0.02 * (t / seconds);
  const x = clamp(W / 2 - ((left + right) / 2) * z, W - W * z, 0);
  const y = clamp(H * 0.45 - cy * z, H - IMAGE_H * z, 0);
  const total = boxes.reduce((sum, b) => sum + b[2], 0);
  let drawn = mark * total, tip = [boxes[0][0], boxes[0][1]];
  const marks = boxes.map(([bx, by, bw, bh], i) => {
    const part = clamp(drawn, 0, bw);
    drawn -= part;
    if (part > 0) tip = [bx + part, by + bh];
    return <div key={i} style={{ position: "absolute", left: bx - 4, top: by - 2, width: part ? part + 8 : 0, height: bh + 4,
      background: "#ffd60a", mixBlendMode: "multiply", borderRadius: 6 }} />;
  });
  const arrive = interpolate(t, [0.4, 0.9], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <div style={{ position: "absolute", left: 40, top: 130, width: W, borderRadius: 36, overflow: "hidden", background: "#fff",
      boxShadow: "0 40px 90px rgba(8,28,56,0.45)", transform: `translateY(${(1 - open) * 900}px) scale(${0.92 + open * 0.08})` }}>
      <div style={{ height: 92, background: "#e7ecf4", display: "flex", alignItems: "center", gap: 16, paddingLeft: 34 }}>
        {["#ff5f57", "#febc2e", "#28c840"].map((c) => <div key={c} style={{ width: 26, height: 26, borderRadius: 13, background: c }} />)}
        <div style={{ marginLeft: 22, background: "#fff", borderRadius: 26, padding: "10px 30px", color: "#334155",
          fontFamily: "Menlo, monospace", fontSize: 30, maxWidth: 760, overflow: "hidden", whiteSpace: "nowrap" }}>
          {board.domain}
        </div>
      </div>
      <div style={{ position: "relative", width: W, height: H, overflow: "hidden" }}>
        <div style={{ position: "absolute", width: W, height: IMAGE_H, transformOrigin: "0 0",
          transform: `translate(${x}px, ${y}px) scale(${z})` }}>
          <Img src={board.image} style={{ width: W, display: "block" }} />
          {marks}
          <svg width="56" height="68" viewBox="0 0 24 29" style={{ position: "absolute", left: tip[0] + arrive * 300,
            top: tip[1] - 8 + arrive * 260 }}>
            <path d="M2 2 L2 23 L7.5 18 L11.5 27 L16 25 L12 16.5 L20 16 Z" fill="#111" stroke="#fff" strokeWidth="1.8" />
          </svg>
        </div>
      </div>
    </div>
  );
};
