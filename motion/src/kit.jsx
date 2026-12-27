import React from "react";
import { createContext, useContext } from "react";
import { AbsoluteFill, Easing, interpolate, random, spring, useCurrentFrame, useVideoConfig } from "remotion";

export const Look = createContext(null);
export const useLook = () => useContext(Look);

export const useTime = () => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  return { frame, fps, t: frame / fps, seconds: durationInFrames / fps };
};

/** 0 to 1 with the look's spring, starting `at` seconds into the scene. Can overshoot. */
export const useSpring = (at = 0, config) => {
  const { frame, fps } = useTime();
  const look = useLook();
  return spring({ frame: frame - Math.round(at * fps), fps, config: config ?? look.spring });
};

export const useEase = (at = 0, dur = 0.5) => {
  const { t } = useTime();
  return interpolate(t, [at, at + dur], [0, 1], {
    extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.bezier(0.22, 1, 0.36, 1),
  });
};

const ctx = typeof document === "undefined" ? null : document.createElement("canvas").getContext("2d");

/** Lines and a font size that fit `width` x `rows`. */
export function fit(look, text, max, width, rows) {
  const words = String(look.upper ? text.toUpperCase() : text).split(/\s+/).filter(Boolean);
  for (let size = max; ; size -= 4) {
    ctx.font = `${look.weight} ${size}px ${look.font}`;
    const lines = [];
    for (const word of words) {
      const trial = lines.length ? `${lines[lines.length - 1]} ${word}` : word;
      if (lines.length && ctx.measureText(trial).width <= width) lines[lines.length - 1] = trial;
      else lines.push(word);
    }
    if ((lines.length <= rows && lines.every((x) => ctx.measureText(x).width <= width)) || size <= 30) {
      return { lines: lines.slice(0, rows), size };
    }
  }
}

export const Words = ({ text, size = 60, width = 900, rows = 2, color, align = "center", style }) => {
  const look = useLook();
  const out = fit(look, text, size, width, rows);
  return (
    <div style={{ width, textAlign: align, color: color ?? look.ink, fontFamily: look.font, fontWeight: look.weight,
      fontSize: out.size, lineHeight: 1.15, ...style }}>
      {out.lines.map((line, i) => <div key={i} style={{ whiteSpace: "nowrap" }}>{line}</div>)}
    </div>
  );
};

export const At = ({ x = 540, y, children, style }) => (
  <div style={{ position: "absolute", left: x, top: y, transform: "translate(-50%, -50%)", ...style }}>{children}</div>
);

export const panel = (look, edge) => ({
  background: look.panel, border: look.border(edge), boxShadow: look.shadow(edge), borderRadius: look.radius,
  boxSizing: "border-box",
});

const ICONS = {
  warning: "M50 8 94 86H6Z M50 36V58 M50 72V73",
  check: "M18 54 42 76 84 26",
  cross: "M24 24 76 76 M76 24 24 76",
  lock: "M30 46V32a20 20 0 0 1 40 0V46 M20 46H80V90H20Z M50 62V74",
  key: "M34 30a20 20 0 1 0 .1 0Z M48 58 86 92 M70 78 80 68",
  phone: "M28 8H72V92H28Z M44 80H56",
  laptop: "M20 20H80V66H20Z M6 80H94",
  robot: "M20 32H80V82H20Z M50 32V16 M50 12V13 M37 52V54 M63 52V54 M36 68H64",
  money: "M50 8a42 42 0 1 0 .1 0Z M62 34C40 26 32 48 50 50S64 72 38 66 M50 22V78",
  clock: "M50 8a42 42 0 1 0 .1 0Z M50 26V52L68 62",
  person: "M50 12a18 18 0 1 0 .1 0Z M16 92C18 46 82 46 84 92Z",
  document: "M22 8H62L80 26V92H22Z M34 42H68 M34 58H68 M34 74H56",
  globe: "M50 8a42 42 0 1 0 .1 0Z M8 50H92 M50 8C22 32 22 68 50 92 M50 8C78 32 78 68 50 92",
  bolt: "M58 6 20 56H48L40 94 80 42H52Z",
  chart: "M10 90H92 M22 90V60 M46 90V42 M70 90V18",
};

/** An icon whose outline draws itself. */
export const Icon = ({ name, size, color, at = 0, stroke = 7 }) => {
  const drawn = useEase(at, 0.9);
  const path = ICONS[name];
  if (!path) return null;
  return (
    <svg viewBox="0 0 100 100" width={size} height={size} style={{ overflow: "visible", display: "block" }}>
      {path.split(/ (?=M)/).map((d, i) => (
        <path key={i} d={d} fill="none" stroke={color} strokeWidth={stroke} strokeLinecap="round"
          strokeLinejoin="round" pathLength="1" strokeDasharray="1" strokeDashoffset={1 - drawn} />
      ))}
    </svg>
  );
};

const dots = (n, seed) =>
  Array.from({ length: n }, (_, i) => [random(`${seed}x${i}`), random(`${seed}y${i}`), random(`${seed}s${i}`)]);

const blob = (x, y, r, color) => (
  <circle cx={x} cy={y} r={r} fill={`url(#g${color.slice(1)})`} />
);

export const Background = ({ seed }) => {
  const look = useLook();
  const { t } = useTime();
  const base = { background: `linear-gradient(165deg, ${look.bg}, ${look.bg2})` };
  const colors = [look.accent, look.accent2, look.good];
  return (
    <AbsoluteFill style={base}>
      <svg width="1080" height="1920">
        <defs>
          {colors.map((c) => (
            <radialGradient key={c} id={`g${c.slice(1)}`}>
              <stop offset="0" stopColor={c} stopOpacity="0.55" />
              <stop offset="1" stopColor={c} stopOpacity="0" />
            </radialGradient>
          ))}
        </defs>
        {look.name === "neon" && (
          <>
            {blob(200 + 120 * Math.sin(t * 0.7), 380, 620, look.accent2)}
            {blob(900, 1200 + 140 * Math.cos(t * 0.5), 700, look.accent)}
            {Array.from({ length: 16 }, (_, i) => {
              const y = 1250 + ((i / 16 + t * 0.12) % 1) ** 2 * 670;
              return <line key={i} x1="0" x2="1080" y1={y} y2={y} stroke={look.accent2} strokeOpacity="0.45" strokeWidth="3" />;
            })}
            {Array.from({ length: 15 }, (_, i) => (
              <line key={`v${i}`} x1={540 + (i - 7) * 60} y1="1250" x2={540 + (i - 7) * 240} y2="1920"
                stroke={look.accent2} strokeOpacity="0.45" strokeWidth="3" />
            ))}
            {dots(46, seed).map(([x, y, s], i) => (
              <circle key={i} cx={x * 1080} cy={(y * 1920 - t * 90 * (0.3 + s) + 4000) % 1920} r={2 + s * 4}
                fill={look.accent} opacity={0.25 + s * 0.6} />
            ))}
          </>
        )}
        {look.name === "poster" && (
          <>
            <g transform={`rotate(${t * 9} 540 560)`} opacity="0.2">
              {Array.from({ length: 18 }, (_, i) => (
                <path key={i} d="M540 560 L2400 400 L2400 720 Z" transform={`rotate(${i * 20} 540 560)`} fill="#ffffff" />
              ))}
            </g>
            {Array.from({ length: 120 }, (_, i) => {
              const x = (i % 12) * 96 + (Math.floor(i / 12) % 2) * 48;
              const y = 1340 + Math.floor(i / 12) * 60;
              return <circle key={i} cx={x} cy={y} r={6 + Math.floor(i / 12) * 2} fill="#111" opacity="0.14" />;
            })}
          </>
        )}
        {look.name === "paper" && (
          <>
            {dots(500, seed).map(([x, y, s], i) => (
              <circle key={i} cx={x * 1080} cy={y * 1920} r={1 + s * 2} fill="#7a6648" opacity="0.18" />
            ))}
            {dots(7, `${seed}p`).map(([x, y, s], i) => (
              <rect key={i} x={x * 1000 - 60} y={y * 1800} width={150 + s * 180} height={120 + s * 140}
                fill={colors[i % 3]} opacity="0.16"
                transform={`rotate(${(s - 0.5) * 50 + Math.sin(t + i) * 4} ${x * 1000} ${y * 1800})`} />
            ))}
          </>
        )}
        {look.name === "terminal" && (
          <>
            {dots(70, seed).map(([x, y, s], i) => (
              <text key={i} x={Math.floor(x * 30) * 36 + 10} y={(y * 1920 + t * 220 * (0.3 + s)) % 1920}
                fill={look.accent} opacity={0.07 + s * 0.16} fontFamily="Menlo" fontSize="30">
                {"01{}<>/$#"[Math.floor(s * 9 + t * 4 * s) % 9]}
              </text>
            ))}
            {Array.from({ length: 240 }, (_, i) => <rect key={i} y={i * 8} width="1080" height="2" fill="#000" opacity="0.35" />)}
            <rect y={(t * 420) % 2100 - 180} width="1080" height="180" fill={look.accent} opacity="0.05" />
          </>
        )}
        {look.name === "sky" && (
          <>
            <defs>
              <radialGradient id="cloud">
                <stop offset="0.3" stopColor="#fff" stopOpacity="0.9" />
                <stop offset="1" stopColor="#fff" stopOpacity="0" />
              </radialGradient>
            </defs>
            {dots(9, `${seed}c`).map(([x, y, s], i) => (
              <g key={i} opacity={0.35 + s * 0.4} transform={`translate(${((x * 1500 + t * (14 + s * 26)) % 1500) - 210} ${y * 1800})`}>
                <ellipse rx={230 + s * 160} ry={95 + s * 55} fill="url(#cloud)" />
                <ellipse cx={90} cy={-50} rx={160 + s * 80} ry={100} fill="url(#cloud)" />
              </g>
            ))}
          </>
        )}
        {look.name === "aurora" && (
          <>
            {blob(300 + 260 * Math.sin(t * 0.8), 420 + 180 * Math.cos(t * 0.6), 640, look.accent2)}
            {blob(820 + 200 * Math.cos(t * 0.7), 900 + 220 * Math.sin(t * 0.9), 660, look.good)}
            {blob(480 + 300 * Math.cos(t * 0.5), 1500, 700, look.accent)}
          </>
        )}
      </svg>
    </AbsoluteFill>
  );
};
