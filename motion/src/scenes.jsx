import React from "react";
import { AbsoluteFill, interpolate } from "remotion";
import { At, Background, Icon, Look, Words, fit, panel, useEase, useLook, useSpring, useTime } from "./kit.jsx";
import { Proof } from "./proof.jsx";
import { THEMES } from "./themes.js";

// Everything stays above y=1120, so the captions underneath stay readable.
const markColor = (look, mark, other) => ({ check: look.good, cross: look.bad, warn: look.warn })[mark] ?? other;
const markIcon = (mark) => (mark === "warn" ? "warning" : mark);
const lean = (look, i) => (i % 2 ? look.tilt : -look.tilt);

const Heading = ({ text, y = 170 }) => {
  const look = useLook();
  const a = useSpring(0.05);
  if (!text) return null;
  const color = look.name === "poster" ? "#fff" : look.onPanel;
  return (
    <At y={y} style={{ transform: `translate(-50%, -50%) translateY(${(1 - a) * -260}px) rotate(${-look.tilt}deg)` }}>
      <div style={{ ...panel(look, look.accent), background: look.name === "poster" ? look.accent : look.panel, padding: "24px 44px" }}>
        <Words text={text} size={60} width={820} color={color} />
      </div>
    </At>
  );
};

/** A panel holding one point: a mark or number on the left, the words beside it. */
const Card = ({ item, w, h, index, size = 54, edge }) => {
  const look = useLook();
  const color = edge ?? markColor(look, item.mark, look.accent2);
  const badge = index !== undefined || ["check", "cross", "warn"].includes(item.mark);
  return (
    <div style={{ ...panel(look, color), width: w, height: h, display: "flex", alignItems: "center", gap: 30, padding: "0 34px" }}>
      {badge && (
        <div style={{ width: 96, height: 96, flexShrink: 0, borderRadius: look.radius > 20 ? 48 : 10, background: color,
          display: "flex", alignItems: "center", justifyContent: "center" }}>
          {index !== undefined
            ? <Words text={String(index)} size={52} width={96} rows={1} color={look.bg2} />
            : <Icon name={markIcon(item.mark)} size={60} color={look.bg2} stroke={11} />}
        </div>
      )}
      <Words text={item.label} size={size} width={w - (badge ? 210 : 80)} rows={3} align="left" color={look.onPanel} />
    </div>
  );
};

const Rings = ({ y, color, r = 190 }) => {
  const { t } = useTime();
  return (
    <svg width="1080" height="1920" style={{ position: "absolute" }}>
      {[0, 1, 2].map((i) => {
        const p = (t * 0.6 + i / 3) % 1;
        return <circle key={i} cx="540" cy={y} r={r + p * 190} fill="none" stroke={color} strokeWidth={10 * (1 - p)} opacity={1 - p} />;
      })}
    </svg>
  );
};

/** The opening scene: the heading slams in word by word. */
const Hook = ({ board }) => {
  const look = useLook();
  const words = board.heading.split(/\s+/).filter(Boolean).slice(0, 7);
  const rows = [];
  for (const word of words) {
    const last = rows[rows.length - 1];
    if (last && `${last.text} ${word}`.length <= 10) last.text += ` ${word}`;
    else rows.push({ text: word });
  }
  const h = Math.min(190, 760 / Math.max(rows.length, 1));
  const top = 720 - (h * rows.length) / 2;
  return (
    <>
      {board.icon && board.icon !== "none" && (
        <At y={250}><Icon name={board.icon} size={250} color={look.accent} stroke={8} /></At>
      )}
      {rows.map((row, i) => <HookRow key={i} text={row.text} i={i} y={top + h * i + h / 2} h={h} loud={i === rows.length - 1} />)}
    </>
  );
};

const HookRow = ({ text, i, y, h, loud }) => {
  const look = useLook();
  const at = 0.06 + i * 0.16;
  const a = useSpring(at, { damping: 12, stiffness: 240 });
  const bar = useEase(at + 0.1, 0.3);
  const size = fit(look, text, h * 0.86, 940, 1).size;
  return (
    <At y={y} style={{ opacity: Math.min(a * 2, 1),
      transform: `translate(-50%, -50%) scale(${interpolate(a, [0, 1], [3, 1])}) rotate(${lean(look, i)}deg)` }}>
      <div style={{ position: "relative", padding: "0 24px" }}>
        {loud && <div style={{ position: "absolute", inset: "4px 0", background: look.accent, borderRadius: look.radius / 3,
          transform: `scaleX(${bar})`, transformOrigin: "left" }} />}
        <Words text={text} size={size} width={940} rows={1} color={loud ? (look.name === "poster" ? "#fff" : look.name === "sky" ? look.onPanel : look.bg2) : look.ink}
          style={{ position: "relative", width: "auto" }} />
      </div>
    </At>
  );
};

const Statement = ({ board, at, variant }) => {
  const look = useLook();
  const { t } = useTime();
  const icon = useSpring(0);
  const card = useSpring(0.25);
  const under = useEase(at[0] ?? 0.9);
  const sweep = useEase(0.6, 0.6);
  const named = board.icon && board.icon !== "none";
  const item = board.items[0];
  const float = Math.sin(t * 2.4) * 16;
  return (
    <>
      {variant === 0 && named && <Rings y={350} color={look.accent} />}
      {named && (
        <At x={variant === 0 ? 540 : 800} y={(variant === 0 ? 350 : 250) + float}
          style={{ transform: `translate(-50%, -50%) scale(${icon}) rotate(${(1 - icon) * -60 + (variant ? 9 : 0)}deg)` }}>
          <Icon name={board.icon} size={variant === 0 ? 300 : 260} color={look.accent} />
        </At>
      )}
      <At y={variant === 0 ? 700 : 660} style={{ transform: `translate(-50%, -50%) translateY(${(1 - card) * 700}px) rotate(${lean(look, 1)}deg)` }}>
        <div style={{ ...panel(look, look.accent), width: 940, padding: "54px 40px" }}>
          <Words text={board.heading} size={104} width={852} rows={3} color={look.onPanel} align={variant ? "left" : "center"} />
          {variant === 1 && <div style={{ height: 16, width: 852, background: look.accent, marginTop: 30, borderRadius: 8,
            transform: `scaleX(${sweep})`, transformOrigin: "left" }} />}
        </div>
      </At>
      {item && (
        <At y={1048} style={{ opacity: under, transform: `translate(-50%, -50%) translateY(${(1 - under) * 70}px)` }}>
          <Words text={item.label} size={56} width={920} color={look.soft} />
        </At>
      )}
    </>
  );
};

const Figure = ({ board, at, variant }) => {
  const look = useLook();
  const figure = board.figure || board.heading;
  const start = Math.max((at[0] ?? 0.8) - 0.7, 0.2);
  const grow = useEase(start, 1.4);
  const bump = useSpring(start + 1.3);
  const found = /\d[\d,]*(\.\d+)?/.exec(figure);
  let now = figure;
  if (found) {
    const places = found[1] ? found[1].length - 1 : 0;
    let value = (parseFloat(found[0].replaceAll(",", "")) * grow).toFixed(places);
    if (found[0].includes(",")) value = Number(value).toLocaleString("en-US", { minimumFractionDigits: places });
    now = figure.slice(0, found.index) + value + figure.slice(found.index + found[0].length);
  }
  const scale = 1 + Math.sin(Math.min(Math.max(bump, 0), 1) * Math.PI) * 0.14;
  return (
    <>
      <Heading text={board.heading} />
      {variant === 0 ? (
        <svg width="1080" height="1120" style={{ position: "absolute" }}>
          <circle cx="540" cy="625" r="300" fill="none" stroke={look.ink} strokeOpacity="0.14" strokeWidth="46" />
          <circle cx="540" cy="625" r="300" fill="none" stroke={look.accent} strokeWidth="46" strokeLinecap="round"
            pathLength="1" strokeDasharray="1" strokeDashoffset={1 - grow * 0.86} transform="rotate(-90 540 625)" />
        </svg>
      ) : (
        [0.3, 0.42, 0.38, 0.55, 0.68, 0.84, 1].map((tall, i) => (
          <Bar key={i} i={i} tall={tall} at={start + i * 0.11} />
        ))
      )}
      <At y={variant === 0 ? 625 : 440} style={{ transform: `translate(-50%, -50%) scale(${scale})` }}>
        <Words text={now} size={200} width={variant === 0 ? 500 : 960} rows={1} color={variant ? look.ink : look.accent} />
      </At>
      {board.items.slice(0, 2).map((item, i) => (
        <Fade key={i} at={at[i]} y={1005 + i * 85}>
          <Words text={item.label} size={i ? 44 : 56} width={940} />
        </Fade>
      ))}
    </>
  );
};

const Bar = ({ i, tall, at }) => {
  const look = useLook();
  const a = useSpring(at);
  return (
    <div style={{ position: "absolute", left: 120 + i * 122, top: 950 - 390 * tall * a, width: 92, height: 390 * tall * a,
      background: i === 6 ? look.accent : look.accent2, border: look.name === "poster" ? "6px solid #111" : "none",
      borderRadius: Math.min(look.radius, 20) }} />
  );
};

const Fade = ({ at, x, y, children }) => {
  const a = useEase(at);
  return <At x={x} y={y} style={{ opacity: a, transform: `translate(-50%, -50%) translateY(${(1 - a) * 60}px)` }}>{children}</At>;
};

/** Something that flies in from a direction. */
const Enter = ({ x, y, at, dx = 0, dy = 0, turn = 0, children }) => {
  const a = useSpring(at);
  return (
    <At x={x} y={y} style={{ opacity: Math.min(a * 3, 1),
      transform: `translate(-50%, -50%) translate(${(1 - a) * dx}px, ${(1 - a) * dy}px) rotate(${turn + (1 - a) * turn * 6}deg)` }}>
      {children}
    </At>
  );
};

const List = ({ board, at, variant }) => {
  const look = useLook();
  const items = board.items.slice(0, 4);
  const grid = variant === 1 && items.length > 2;
  const h = Math.min((730 - 34 * (items.length - 1)) / Math.max(items.length, 1), 230);
  const top = 700 - (h * items.length + 34 * (items.length - 1)) / 2;
  return (
    <>
      <Heading text={board.heading} />
      {items.map((item, i) => {
        if (grid) {
          const wide = items.length === 3 && i === 2;
          const color = markColor(look, item.mark, i % 3 ? look.accent2 : look.accent);
          return (
            <Enter key={i} x={wide ? 540 : 300 + (i % 2) * 480} y={485 + Math.floor(i / 2) * 390} at={at[i]} dy={500} turn={lean(look, i)}>
              <div style={{ ...panel(look, color), width: wide ? 930 : 450, height: 360, display: "flex", flexDirection: "column",
                alignItems: "center", justifyContent: "center", gap: 26 }}>
                <Icon name={markIcon(item.mark) === "none" ? board.icon : markIcon(item.mark)} size={100} color={color} at={at[i]} stroke={10} />
                <Words text={item.label} size={52} width={wide ? 860 : 390} rows={3} color={look.onPanel} />
              </div>
            </Enter>
          );
        }
        return (
          <Enter key={i} x={540} y={top + i * (h + 34) + h / 2} at={at[i]} dx={i % 2 ? 1100 : -1100} turn={lean(look, i)}>
            <Card item={item} w={930} h={h} />
          </Enter>
        );
      })}
    </>
  );
};

const Steps = ({ board, at, variant }) => {
  const look = useLook();
  const items = board.items.slice(0, 4);
  const h = Math.min((760 - 62 * (items.length - 1)) / Math.max(items.length, 1), 200);
  const top = 700 - (h * items.length + 62 * (items.length - 1)) / 2;
  const w = variant ? 780 : 930;
  return (
    <>
      <Heading text={board.heading} />
      {items.map((item, i) => {
        const y = top + i * (h + 62) + h / 2;
        const x = variant ? 460 + (i * 160) / Math.max(items.length - 1, 1) : 540;
        return (
          <div key={i}>
            {i > 0 && <Arrow x={variant ? x - 120 : 540} y={y - h / 2 - 31} at={at[i] - 0.15} />}
            <Enter x={x} y={y} at={at[i]} dx={variant ? 900 : 0} dy={variant ? 0 : -220} turn={variant ? 0 : lean(look, i)}>
              <Card item={item} w={w} h={h} index={i + 1} edge={look.accent} />
            </Enter>
          </div>
        );
      })}
    </>
  );
};

const Arrow = ({ x, y, at }) => {
  const look = useLook();
  const a = useEase(at, 0.3);
  return (
    <svg width="80" height="80" style={{ position: "absolute", left: x - 40, top: y - 40, opacity: a }}>
      <path d={`M40 4 V${4 + 62 * a} M18 ${44 * a} L40 ${66 * a} L62 ${44 * a}`} fill="none" stroke={look.accent}
        strokeWidth="12" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
};

const Compare = ({ board, at, variant }) => {
  const look = useLook();
  const items = board.items.slice(0, 2);
  const badge = useSpring(at[1] ?? 1);
  const side = variant === 1;
  return (
    <>
      <Heading text={board.heading} />
      {items.map((item, i) => {
        const color = markColor(look, item.mark, i ? look.accent : look.accent2);
        const way = i ? 1 : -1;
        return (
          <Enter key={i} x={side ? 300 + i * 480 : 540} y={side ? 680 : 480 + i * 430} at={at[i]} dx={way * 1100} turn={lean(look, i)}>
            <div style={{ ...panel(look, color), width: side ? 450 : 920, height: side ? 700 : 360, display: "flex",
              flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 36 }}>
              <Icon name={item.mark === "none" ? board.icon : markIcon(item.mark)} size={side ? 190 : 130} color={color} at={at[i] + 0.2} stroke={10} />
              <Words text={item.label} size={72} width={side ? 390 : 840} rows={side ? 4 : 2} color={look.onPanel} />
            </div>
          </Enter>
        );
      })}
      {items.length === 2 && (
        <At y={side ? 330 : 695} style={{ transform: `translate(-50%, -50%) scale(${badge}) rotate(${(1 - badge) * 180}deg)` }}>
          <div style={{ width: 140, height: 140, borderRadius: 70, background: look.accent, border: `8px solid ${look.bg}`,
            display: "flex", alignItems: "center", justifyContent: "center" }}>
            <Words text="VS" size={60} width={120} rows={1} color={look.name === "poster" ? "#fff" : look.bg2} />
          </div>
        </At>
      )}
    </>
  );
};

const Ranking = ({ board, at, variant }) => {
  const look = useLook();
  const items = board.items.slice(0, 4);
  const climb = useEase(at[0] ?? 0.8, 1.8);
  const crown = useSpring((at[0] ?? 0.8) + 1.6);
  if (!items.length) return null;
  const n = items.length;
  if (variant === 1) {
    const places = [[540, 440], [220, 320], [860, 250], [540, 150]];
    return (
      <>
        <Heading text={board.heading} />
        {items.slice(0, 3).map((item, i) => {
          const [x, tall] = places[i];
          return (
            <Enter key={i} x={x} y={1110 - tall / 2} at={i ? 0.3 + i * 0.2 : at[0]} dy={700}>
              <div style={{ ...panel(look, i ? look.accent2 : look.accent), width: 300, height: tall, display: "flex",
                alignItems: "center", justifyContent: "center" }}>
                <Words text={String(i + 1)} size={130} width={260} rows={1} color={i ? look.accent2 : look.accent} />
              </div>
            </Enter>
          );
        })}
        {items.slice(0, 3).map((item, i) => (
          <Fade key={i} at={i ? 0.6 + i * 0.2 : at[0] + 0.3} x={places[i][0]} y={1110 - places[i][1] - 110}>
            <Words text={item.label} size={50} width={300} rows={3} />
          </Fade>
        ))}
      </>
    );
  }
  const row = (place) => 390 + place * 185;
  return (
    <>
      <Heading text={board.heading} />
      {items.slice(1).map((item, i) => {
        const moved = interpolate(climb, [((n - 2 - i) / n) * 0.7, ((n - 2 - i) / n) * 0.7 + 0.3], [0, 1],
          { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
        return (
          <Enter key={i} x={540} y={row(i + moved)} at={0.1 + i * 0.1} dx={-900}>
            <Card item={{ ...item, mark: "none" }} w={880} h={155} size={48} index={Math.round(i + 1 + moved)} />
          </Enter>
        );
      })}
      <At y={row((n - 1) * (1 - climb))} style={{ transform: `translate(-50%, -50%) scale(${1 + crown * 0.05})` }}>
        <Card item={{ ...items[0], mark: "none" }} w={950} h={170} size={58} edge={look.accent}
          index={Math.round((n - 1) * (1 - climb)) + 1} />
      </At>
    </>
  );
};

const Message = ({ board, at, variant }) => {
  const look = useLook();
  const { t } = useTime();
  const [first, second] = board.items;
  const window = useSpring(0.15);
  const typed = useEase(at[0] ?? 0.6, 1.1);
  const reply = useSpring(at[1] ?? 2);
  if (!first) return <Statement board={board} at={at} variant={variant} />;
  const phone = variant === 1;
  const w = phone ? 700 : 940;
  const shown = first.label.slice(0, Math.ceil(first.label.length * typed));
  const whole = fit({ ...look, upper: false }, first.label, 68, w - 120, 4);
  const cursor = Math.floor(t * 3) % 2 || typed < 1 ? "▌" : " ";
  return (
    <>
      <Heading text={board.heading} />
      <At y={phone ? 710 : 540} style={{ transform: `translate(-50%, -50%) scale(${window}) rotate(${lean(look, 0)}deg)` }}>
        <div style={{ width: w, height: phone ? 800 : 460, background: "#ffffff", borderRadius: phone ? 80 : 28,
          border: phone ? "22px solid #11141c" : look.border(look.accent), boxShadow: look.shadow(look.accent), overflow: "hidden" }}>
          <div style={{ height: 96, background: "#e3e9f2", display: "flex", alignItems: "center", gap: 18, paddingLeft: 40 }}>
            {["#ff5f57", "#febc2e", "#28c840"].map((c) => <div key={c} style={{ width: 30, height: 30, borderRadius: 15, background: c }} />)}
          </div>
          <div style={{ margin: phone ? "50px 26px" : "40px 40px", padding: 26, borderRadius: 34,
            background: phone ? "#e8efff" : "transparent", color: "#111827", fontFamily: look.font, fontWeight: look.weight,
            fontSize: whole.size, lineHeight: 1.25 }}>
            {shown}<span style={{ color: look.accent2 }}>{cursor}</span>
          </div>
        </div>
      </At>
      {second && (
        <At y={phone ? 910 : 960} style={{ opacity: Math.min(reply * 3, 1),
          transform: `translate(-50%, -50%) translateY(${(1 - reply) * 260}px) scale(${0.7 + reply * 0.3})` }}>
          {/* Solid backing: some looks have see-through cards, which vanish over the white window. */}
          <div style={{ background: look.bg2, borderRadius: look.radius }}>
            <Card item={second} w={phone ? 780 : 940} h={190} size={52} edge={markColor(look, second.mark, look.accent)} />
          </div>
        </At>
      )}
    </>
  );
};

const Timeline = ({ board, at, variant }) => {
  const look = useLook();
  const items = board.items.slice(0, 4);
  if (!items.length) return <Heading text={board.heading} />;
  const gap = 780 / items.length;
  const x = variant ? 540 : 150;
  const y = (i) => 340 + gap * i + gap / 2;
  return (
    <>
      <Heading text={board.heading} />
      <Line x={x} y1={y(0)} y2={y(items.length - 1)} until={at[items.length - 1]} />
      {items.map((item, i) => {
        const left = variant && i % 2 === 0;
        return (
          <div key={i}>
            <Enter x={x} y={y(i)} at={at[i]}>
              <div style={{ width: 66, height: 66, borderRadius: 33, background: markColor(look, item.mark, look.accent), border: `8px solid ${look.ink}` }} />
            </Enter>
            <Enter x={variant ? (left ? 265 : 815) : 620} y={y(i)} at={at[i] + 0.08} dx={left ? -700 : 700} turn={lean(look, i)}>
              <Card item={{ ...item, mark: "none" }} w={variant ? 450 : 810} h={Math.min(gap - 24, 190)} size={46} edge={look.accent2} />
            </Enter>
          </div>
        );
      })}
    </>
  );
};

const Line = ({ x, y1, y2, until }) => {
  const look = useLook();
  const a = useEase(0.2, Math.max(until - 0.2, 0.6));
  return <div style={{ position: "absolute", left: x - 7, top: y1, width: 14, height: (y2 - y1) * a, background: look.ink, opacity: 0.5 }} />;
};

const STYLES = { statement: Statement, number: Figure, list: List, steps: Steps, compare: Compare, ranking: Ranking,
  message: Message, timeline: Timeline, proof: Proof };

/** How a scene arrives. A different one each scene. */
function arrival(kind, p) {
  if (kind === 0) return { transform: `scale(${1 + (1 - p) * 0.35})` };
  if (kind === 1) return { transform: `translateX(${(1 - p) * 1080}px) skewX(${(1 - p) * -12}deg)` };
  if (kind === 2) return { clipPath: `circle(${p * 150}% at 50% 32%)` };
  return { transform: `translateY(${(1 - p) * 500}px) rotate(${(1 - p) * 8}deg)` };
}

export const Scene = ({ board, at, theme, variant, number = 0 }) => {
  const look = THEMES[theme % THEMES.length];
  return (
    <Look.Provider value={look}>
      <Stage board={board} at={at} variant={variant} number={number} />
    </Look.Provider>
  );
};

const Stage = ({ board, at, variant, number }) => {
  const look = useLook();
  const { t } = useTime();
  const p = useEase(0, 0.32);
  const flash = interpolate(t, [0, 0.16], [0.7, 0], { extrapolateRight: "clamp" });
  const Body = number === 0 ? Hook : (STYLES[board.style] ?? Statement);
  const shake = number === 0 && t < 0.9 ? Math.sin(t * 90) * 14 * (1 - t / 0.9) : 0;
  return (
    <AbsoluteFill style={{ overflow: "hidden" }}>
      <Background seed={`${number}`} />
      <AbsoluteFill style={number === 0 ? { transform: `translate(${shake}px, ${-shake / 2}px)` } : arrival((number + variant) % 4, p)}>
        <AbsoluteFill style={{ transform: `scale(${1 + Math.min(t, 12) * 0.006})`, transformOrigin: "540px 600px" }}>
          <Body board={board} at={at} variant={variant} />
        </AbsoluteFill>
      </AbsoluteFill>
      {number > 0 && <AbsoluteFill style={{ background: look.accent, opacity: flash }} />}
    </AbsoluteFill>
  );
};
