// Each video gets one look. Only fonts that come with the computer are used, so nothing is fetched while rendering.
export const THEMES = [
  {
    name: "neon", font: "'Avenir Next', sans-serif", weight: 800, upper: true,
    bg: "#070b1f", bg2: "#1b0b3a", ink: "#ffffff", soft: "#a9b6ff", panel: "rgba(24,30,72,0.88)", onPanel: "#ffffff",
    accent: "#22e6ff", accent2: "#ff3fd0", good: "#3dffa2", bad: "#ff4d6d", warn: "#ffd23f",
    radius: 36, border: (c) => `4px solid ${c}`, shadow: (c) => `0 0 34px ${c}99, inset 0 0 24px ${c}33`,
    spring: { damping: 11, stiffness: 140 }, tilt: 0,
  },
  {
    name: "poster", font: "Impact, 'Arial Black', sans-serif", weight: 400, upper: true,
    bg: "#ffcf1a", bg2: "#ff9f1c", ink: "#111111", soft: "#3a2a00", panel: "#fffaf0", onPanel: "#111111",
    accent: "#ff3b30", accent2: "#1746ff", good: "#009b54", bad: "#e0261c", warn: "#ff7a00",
    radius: 10, border: () => "8px solid #111", shadow: () => "16px 16px 0 #111",
    spring: { damping: 14, stiffness: 260 }, tilt: 2,
  },
  {
    name: "paper", font: "'American Typewriter', Georgia, serif", weight: 700, upper: false,
    bg: "#efe6d4", bg2: "#e2d3b8", ink: "#2b241c", soft: "#6d5f4c", panel: "#fffdf7", onPanel: "#2b241c",
    accent: "#d1495b", accent2: "#00798c", good: "#2e7d4f", bad: "#c0392b", warn: "#e09f3e",
    radius: 8, border: () => "none", shadow: () => "0 18px 30px rgba(60,40,10,0.28)",
    spring: { damping: 9, stiffness: 120 }, tilt: 3.5,
  },
  {
    name: "terminal", font: "Menlo, Monaco, monospace", weight: 700, upper: false,
    bg: "#03100a", bg2: "#000000", ink: "#d8ffe6", soft: "#63b384", panel: "rgba(6,32,19,0.94)", onPanel: "#d8ffe6",
    accent: "#35ff7a", accent2: "#ffb000", good: "#35ff7a", bad: "#ff5c57", warn: "#ffb000",
    radius: 6, border: (c) => `3px solid ${c}`, shadow: (c) => `0 0 22px ${c}55`,
    spring: { damping: 30, stiffness: 320 }, tilt: 0,
  },
  {
    name: "aurora", font: "Futura, 'Trebuchet MS', sans-serif", weight: 700, upper: false,
    bg: "#2a0f5e", bg2: "#0b2f6b", ink: "#ffffff", soft: "#e3d7ff", panel: "rgba(255,255,255,0.15)", onPanel: "#ffffff",
    accent: "#ffe45e", accent2: "#ff6fa5", good: "#6dffc4", bad: "#ff7a8a", warn: "#ffc15e",
    radius: 56, border: () => "2px solid rgba(255,255,255,0.45)", shadow: () => "0 30px 60px rgba(8,0,40,0.45)",
    spring: { damping: 13, stiffness: 100 }, tilt: 0,
  },
  {
    name: "sky", font: "'Avenir Next', sans-serif", weight: 800, upper: false,
    bg: "#245a96", bg2: "#8fc0e8", ink: "#ffffff", soft: "#10233d", panel: "#ffffff", onPanel: "#111827",
    accent: "#ffd60a", accent2: "#f97316", good: "#15803d", bad: "#dc2626", warn: "#d97706",
    radius: 40, border: () => "none", shadow: () => "0 30px 70px rgba(10,30,60,0.35)",
    spring: { damping: 18, stiffness: 160 }, tilt: 0,
  },
];
