// Several short shots per scene, each in a window that moves. A trial style: the studio does not use it yet.
import React from "react";
import { AbsoluteFill, Img, Sequence, interpolate } from "remotion";
import { Background, Icon, Look, useEase, useSpring, useTime } from "./kit.jsx";
import { THEMES } from "./themes.js";

// An optional presenter: add an avatar.jsx here that exports Host. Without one, reels are drawn without a presenter.
const files = require.context("./", false, /^\.\/avatar\.jsx$/);
const Host = files.keys().length ? files(files.keys()[0]).Host : null;

const FONT = "'Avenir Next', sans-serif", MONO = "Menlo, monospace";
const clamp = (v, lo = 0, hi = 1) => Math.min(Math.max(v, lo), hi);
const ramp = (t, a, b) => clamp((t - a) / (b - a));
const INK = "#111827", YELLOW = "#ffd60a", RED = "#ef4444", GREEN = "#22c55e";

const Text = ({ size, color = INK, weight = 800, children, style }) => (
  <div style={{ fontFamily: FONT, fontSize: size, fontWeight: weight, color, lineHeight: 1.12, ...style }}>{children}</div>
);

const Pointer = ({ x, y, press = 0 }) => (
  <svg width="70" height="85" viewBox="0 0 24 29" style={{ position: "absolute", left: x, top: y, transform: `scale(${1 - press * 0.2})`,
    transformOrigin: "0 0", filter: "drop-shadow(0 8px 8px rgba(0,0,0,.35))" }}>
    <path d="M2 2 L2 23 L7.5 18 L11.5 27 L16 25 L12 16.5 L20 16 Z" fill="#111" stroke="#fff" strokeWidth="1.8" />
  </svg>
);

/** A window with the resize handles of a design tool. */
const Window = ({ x = 50, y = 150, w = 980, h = 900, title, dark, tag, children }) => (
  <div style={{ position: "absolute", left: x, top: y, width: w, height: h }}>
    <div style={{ width: w, height: h, borderRadius: 34, overflow: "hidden", background: dark ? "#0d1526" : "#fff",
      boxShadow: "0 45px 90px rgba(8,28,56,.45)" }}>
      {title !== undefined && (
        <div style={{ height: 84, background: dark ? "#18233b" : "#e7ecf4", display: "flex", alignItems: "center", gap: 14, paddingLeft: 30 }}>
          {["#ff5f57", "#febc2e", "#28c840"].map((c) => <div key={c} style={{ width: 24, height: 24, borderRadius: 12, background: c }} />)}
          <Text size={28} weight={600} color={dark ? "#9fb0cf" : "#475569"} style={{ marginLeft: 20, fontFamily: MONO }}>{title}</Text>
        </div>
      )}
      <div style={{ position: "relative", width: w, height: h - (title === undefined ? 0 : 84), overflow: "hidden" }}>{children}</div>
    </div>
    {[[0, 0], [w, 0], [0, h], [w, h]].map(([px, py], i) => (
      <div key={i} style={{ position: "absolute", left: px - 13, top: py - 13, width: 20, height: 20, background: "#fff", border: "3px solid #2563eb" }} />
    ))}
    {tag && (
      <div style={{ position: "absolute", right: 0, top: -52, background: "rgba(8,20,40,.6)", borderRadius: 10, padding: "4px 16px" }}>
        <Text size={24} weight={700} color="#fff">ILLUSTRATION</Text>
      </div>
    )}
  </div>
);

/** A skill being installed with one click, then the passwords leaving. */
const Install = () => {
  const { t, seconds } = useTime();
  const press = ramp(t, 0.75, 0.85) - ramp(t, 0.9, 1.0);
  const bad = t > 1.25;
  const shake = bad ? Math.sin(t * 90) * 14 * (1 - ramp(t, 1.25, 1.8)) : 0;
  return (
    <div style={{ position: "absolute", inset: 0, transform: `translateX(${shake}px)` }}>
      <Window x={90} y={230} w={900} h={640} tag>
        <div style={{ padding: 60 }}>
          <Text size={38} color="#64748b" weight={700}>Popular agent skill</Text>
          <Text size={66} style={{ marginTop: 18 }}>react-best-practices</Text>
          <Text size={38} color="#64748b" weight={600} style={{ marginTop: 14 }}>★ Trending · 200k+ installs</Text>
          <div style={{ marginTop: 70, height: 140, borderRadius: 30, background: bad ? RED : INK, display: "flex", alignItems: "center", justifyContent: "center" }}>
            <Text size={56} color="#fff">{bad ? "Running script…" : t > 0.85 ? "Installing…" : "Install"}</Text>
          </div>
        </div>
      </Window>
      <Pointer x={interpolate(ramp(t, 0.1, 0.75), [0, 1], [1000, 580])} y={interpolate(ramp(t, 0.1, 0.75), [0, 1], [1100, 680])} press={press} />
      {bad && Array.from({ length: 22 }, (_, i) => {
        const p = (ramp(t, 1.25, seconds) * 1.8 + i / 22) % 1;
        return (
          <Text key={i} size={52} color={YELLOW} style={{ position: "absolute", left: 540 + Math.cos(i * 2.4) * p * 620,
            top: 800 + Math.sin(i * 2.4) * p * 620 - p * 200, opacity: 1 - p, fontFamily: MONO, textShadow: "0 3px 8px #000" }}>
            ••••
          </Text>
        );
      })}
    </div>
  );
};

/** The real page scrolling down to the sentence, which is then marked. */
const Page = ({ shot }) => {
  const { t, seconds } = useTime();
  const scale = 980 / 920, view = 900 - 84;
  const boxes = shot.boxes.map((b) => b.map((v) => v * scale));
  const cy = (boxes[0][1] + boxes.at(-1)[1] + boxes.at(-1)[3]) / 2;
  const target = clamp(cy - view * 0.45, 0, shot.height * scale - view);
  const scroll = target * useEase(0.15, Math.min(1.3, seconds * 0.5));
  const mark = ramp(t, seconds * 0.55, seconds * 0.8);
  const zoom = 1 + 0.16 * useEase(seconds * 0.5, 0.6);
  const last = boxes.at(-1);
  return (
    <Window title={shot.domain}>
      <div style={{ position: "absolute", inset: 0, transformOrigin: `50% ${cy - target}px`, transform: `scale(${zoom})` }}>
        <div style={{ position: "relative", transform: `translateY(${-scroll}px)` }}>
          <Img src={shot.image} style={{ width: 980, display: "block" }} />
          {boxes.map(([x, y, w, h], i) => (
            <div key={i} style={{ position: "absolute", left: x - 4, top: y - 2, height: h + 4, borderRadius: 6, background: YELLOW,
              mixBlendMode: "multiply", width: (w + 8) * clamp(mark * boxes.length - i) }} />
          ))}
          <Pointer x={last[0] + last[2] * mark + (1 - mark) * 220} y={last[1] + last[3] - 10 + (1 - mark) * 200} />
        </div>
      </div>
    </Window>
  );
};

const Count = ({ shot }) => {
  const { seconds } = useTime();
  const p = useEase(0.1, Math.min(1.4, seconds * 0.6));
  return (
    <Window x={70} y={300} w={940} h={620} dark title={shot.title}>
      <div style={{ padding: "50px 56px" }}>
        <Text size={34} color="#8ea3c7">{shot.label}</Text>
        <Text size={188} color="#fff" style={{ marginTop: 12 }}>~{Math.round(shot.value * p).toLocaleString("en-US")}</Text>
        <div style={{ marginTop: 46, display: "flex", flexWrap: "wrap", gap: 8 }}>
          {Array.from({ length: 100 }, (_, i) => (
            <div key={i} style={{ width: 24, height: 24, borderRadius: 5, background: i < p * 100 ? RED : "#22304d" }} />
          ))}
        </div>
      </div>
    </Window>
  );
};

const Stamp = ({ shot }) => {
  const a = useSpring(0, { damping: 11, stiffness: 200 });
  const line = useEase(0.35, 0.4);
  return (
    <div style={{ position: "absolute", left: 0, width: 1080, top: 380, textAlign: "center", transform: `scale(${interpolate(a, [0, 1], [2.6, 1])})` }}>
      <Text size={46} color="#fff">{shot.over}</Text>
      <div style={{ display: "inline-block", position: "relative", marginTop: 40, padding: "26px 40px", background: INK, borderRadius: 24, transform: "rotate(-4deg)" }}>
        <Text size={94} color={YELLOW}>{shot.text}</Text>
        <div style={{ position: "absolute", left: 40, bottom: 14, height: 10, width: `calc((100% - 80px) * ${line})`, background: RED }} />
      </div>
    </div>
  );
};

const Terminal = ({ shot }) => {
  const { t } = useTime();
  const typed = shot.command.slice(0, Math.floor(ramp(t, 0.1, 1.1) * shot.command.length));
  return (
    <Window x={60} y={250} w={960} h={700} dark title="terminal" tag>
      <div style={{ padding: 46, fontFamily: MONO, color: "#d8ffe6", fontSize: 32, lineHeight: 1.6, wordBreak: "break-all" }}>
        <span style={{ color: GREEN }}>$ </span>{typed}
        <span style={{ opacity: Math.floor(t * 4) % 2 ? 0 : 1 }}>▌</span>
        {shot.lines.map((l, i) => t > 1.2 + i * 0.24 && <div key={i} style={{ color: "#8ea3c7" }}>{l}</div>)}
      </div>
    </Window>
  );
};

/** A list in which the copy climbs past everything to the top. */
const Ranking = ({ shot }) => {
  const climb = useEase(0.35, 1.3);
  const names = ["another-skill", "design-helper", "test-writer", "docs-builder"];
  const rows = [...names.map((n, i) => ({ name: n, mine: false, at: i + climb })), { name: shot.name, mine: true, at: 4 * (1 - climb) }];
  return (
    <Window x={60} y={190} w={960} h={840} title="Hot skills" tag>
      {rows.map((r) => (
        <div key={r.name} style={{ position: "absolute", left: 30, right: 30, top: 30 + r.at * 140, height: 120, borderRadius: 22,
          display: "flex", alignItems: "center", justifyContent: "space-between", padding: "0 28px", zIndex: r.mine ? 2 : 1,
          background: r.mine ? "#fff3b0" : "#f1f5f9", boxShadow: r.mine ? "0 16px 34px rgba(0,0,0,.25)" : "none" }}>
          <Text size={r.mine ? 34 : 36} style={{ fontFamily: MONO }} color={r.mine ? INK : "#94a3b8"}>{r.name}</Text>
          <Text size={46} color={r.mine ? RED : "#cbd5e1"}>{r.mine ? Math.round(shot.value * climb).toLocaleString("en-US") : "—"}</Text>
        </div>
      ))}
    </Window>
  );
};

/** Two cards that look the same until one is stamped. */
const Twins = ({ shot }) => {
  const stamp = useSpring(0.7, { damping: 10, stiffness: 220 });
  const split = useSpring(0.05);
  return (
    <>
      {[0, 1].map((i) => (
        <Window key={i} x={90} y={170 + i * 470 + (i ? 1 : -1) * (1 - split) * 260} w={900} h={380} tag={i === 0}>
          <div style={{ padding: 50 }}>
            <Text size={34} color="#64748b">{i ? "The copy" : "The one you know"}</Text>
            <Text size={46} style={{ marginTop: 26, fontFamily: MONO }}>{shot.name}</Text>
            <div style={{ marginTop: 40, width: 620, height: 20, borderRadius: 10, background: "#e2e8f0" }} />
            <div style={{ marginTop: 22, width: 430, height: 20, borderRadius: 10, background: "#e2e8f0" }} />
          </div>
          {i === 1 && stamp > 0.01 && (
            <div style={{ position: "absolute", right: 46, bottom: 36, border: `10px solid ${RED}`, borderRadius: 18, padding: "4px 30px",
              transform: `rotate(-12deg) scale(${interpolate(stamp, [0, 1], [2.8, 1])})`, opacity: clamp(stamp * 2) }}>
              <Text size={82} color={RED}>FAKE</Text>
            </div>
          )}
        </Window>
      ))}
      <div style={{ position: "absolute", left: 480, top: 530 }}><Icon name="warning" size={120} color={YELLOW} stroke={9} /></div>
    </>
  );
};

const KINDS = { install: Install, page: Page, count: Count, stamp: Stamp, terminal: Terminal, ranking: Ranking, twins: Twins };
const ENTRIES = [[0, 700, 0], [900, 0, 5], [0, 0, 0], [-900, 0, -5]]; // x, y, tilt each shot flies in from

const Shot = ({ shot, index, hosted }) => {
  const { t, seconds } = useTime();
  const a = useSpring(0, { damping: 16, stiffness: 190, mass: 0.7 });
  const [x, y, r] = ENTRIES[index % ENTRIES.length];
  const out = ramp(t, seconds - 0.16, seconds);
  const grow = x || y ? 1 : interpolate(a, [0, 1], [0.35, 1]);
  const Kind = KINDS[shot.kind];
  return (
    <AbsoluteFill style={hosted ? { transformOrigin: "540px 0", transform: "scale(0.86)" } : { top: 160 }}>
    <AbsoluteFill style={{ opacity: 1 - out, transformOrigin: "540px 620px",
      transform: `translate(${(1 - a) * x}px, ${(1 - a) * y}px) rotate(${(1 - a) * r}deg) scale(${grow * (1 + 0.035 * (t / seconds) + out * 0.25)})` }}>
      <Kind shot={shot} />
    </AbsoluteFill>
    </AbsoluteFill>
  );
};

export const Reel = ({ shots = [], first = 0, number = 0, host: asked }) => {
  const { fps, seconds } = useTime();
  const host = Host && asked;
  return (
    <Look.Provider value={THEMES.find((x) => x.name === "sky")}>
      <AbsoluteFill>
        <Background seed={`reel${number}`} />
        {shots.map((shot, i) => {
          const from = Math.round(shot.at * fps), to = Math.round((shots[i + 1]?.at ?? seconds) * fps);
          return (
            <Sequence key={i} from={from} durationInFrames={Math.max(to - from, 6)}>
              <Shot shot={shot} index={first + i} hosted={Boolean(host)} />
            </Sequence>
          );
        })}
        {host && <Host {...host} />}
      </AbsoluteFill>
    </Look.Provider>
  );
};
