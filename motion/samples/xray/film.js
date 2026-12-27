// Lemo-Opuscar sample, Security X-ray style: a parcel goes through the scanner and shows what it carries.
import { THREE, V, X, item, rbox, boxShell, cylShell, flat, spring, tube, makeEngine, mulberry, seg, eio, eo, back,
  ORG, MET, ALU, PVC, PCB } from "/styles/security-xray/demo/xr.js";

const W = 1080, H = 1920, B = 60 / 123;
const VIEW = [0, 470, 1080, 960];
const MONO = "Menlo, monospace", SANS = "'Avenir Next', sans-serif";
const AMBER = "rgb(255,178,58)", RED = "rgb(255,74,64)", PALE = "#8fc7ff", INK = "#eef4ff", DIM = "#7f93b5";

const out = document.getElementById("out");
out.width = W; out.height = H;
const g = out.getContext("2d");
const E = makeEngine(W, H);
const view = E.makeView(30, 1.4);
view.up.set(0, 0, -1);
view.cam.position.set(0, 1.08, 0.0001);

const parcel = item("parcel");
E.scene.add(parcel);
boxShell(0.5, 0.2, 0.44, 0.006, 0.0035, ORG, 1.1, parcel).forEach((m) => m.position.set(0, 0.1, 0));
X(rbox(0.5, 0.002, 0.05, 0.0008), ORG, 2.2, parcel).position.set(0, 0.2, 0);
// packing foam in the corners
const r = mulberry(7);
for (let i = 0; i < 46; i++) {
  const side = i % 2 ? 1 : -1;
  X(new THREE.SphereGeometry(0.013 + r() * 0.008, 12, 10), ORG, 0.55, parcel, { lump: 0.5, seed: i })
    .position.set(side * (0.165 + r() * 0.065), 0.03 + r() * 0.12, -0.19 + r() * 0.38);
}
// the friendly robot, lying on its back
const at = (meshes, x, y, z) => [].concat(meshes).forEach((m) => m.position.set(x, y, z));
at(boxShell(0.19, 0.08, 0.17, 0.02, 0.003, PVC, 0.8, parcel), 0, 0.06, 0.03);
at(boxShell(0.14, 0.07, 0.1, 0.02, 0.003, ALU, 1.3, parcel), 0, 0.06, -0.12);
X(rbox(0.1, 0.004, 0.03, 0.001), PCB, 2.2, parcel).position.set(0, 0.05, -0.088);
for (const s of [-1, 1]) {
  X(new THREE.CylinderGeometry(0.015, 0.015, 0.012, 32), MET, 1.1, parcel).position.set(s * 0.034, 0.09, -0.13);
  tube([V(s * 0.095, 0.06, -0.02), V(s * 0.135, 0.06, 0.01), V(s * 0.14, 0.06, 0.07)], 0.011, PVC, 1.2, parcel, 60);
  X(new THREE.SphereGeometry(0.017, 20, 14), ALU, 1.2, parcel).position.set(s * 0.14, 0.06, 0.085);
  at(cylShell(0.02, 0.05, 0.003, ALU, 1.4, parcel).map((m) => { m.geometry.rotateX(Math.PI / 2); return m; }), s * 0.05, 0.05, 0.14);
}
const antenna = spring(0.006, 0.035, 5, 0.0014, MET, 1.2, parcel);
antenna.rotation.x = Math.PI / 2;
antenna.position.set(0, 0.06, -0.185);
// what it should not be carrying: a ring of keys
const keyShape = (len) => {
  const s = new THREE.Shape();
  s.absarc(0, 0, 0.0165, Math.PI * 0.25, Math.PI * 1.75, false);
  s.lineTo(0.02, -0.005);
  for (let i = 0; i < 4; i++) { const x = 0.032 + i * 0.011; s.lineTo(x, -0.005); s.lineTo(x + 0.002, -0.012 + (i % 2) * 0.004); s.lineTo(x + 0.006, -0.012 + (i % 2) * 0.004); s.lineTo(x + 0.007, -0.005); }
  s.lineTo(len, -0.003); s.lineTo(len, 0.004); s.lineTo(0.02, 0.005); s.lineTo(0.0117, 0.0117);
  const hole = new THREE.Path(); hole.absarc(-0.005, 0, 0.005, 0, Math.PI * 2, true); s.holes.push(hole);
  return s;
};
X(new THREE.TorusGeometry(0.02, 0.0022, 10, 48).rotateX(Math.PI / 2), MET, 1.5, parcel).position.set(-0.045, 0.062, 0.005);
[-1.15, -0.5, 0.15].forEach((turn, i) => {
  const k = new THREE.Group();
  k.position.set(-0.045, 0.055 + i * 0.006, 0.005); k.rotation.y = turn; parcel.add(k);
  flat(keyShape(0.085), 0.004, MET, 0.95, k).position.x = 0.026;
});

const text = (s, x, y, size, color, { font = SANS, weight = 800, align = "center", a = 1 } = {}) => {
  g.globalAlpha = a; g.font = `${weight} ${size}px ${font}`; g.fillStyle = color; g.textAlign = align; g.fillText(s, x, y); g.globalAlpha = 1;
};
const pop = (t, a) => back(seg(t, a, a + 0.28), 2.2);

window.DUR = 6;
window.render = (t) => {
  const split = -0.05 + 1.1 * seg(t, 0.12, B * 4 - 0.1);
  const box = eo(seg(t, B * 4, B * 4 + 0.3)), zoom = eio(seg(t, B * 5, B * 6.6));
  const s = 1 + zoom * 1.35 + seg(t, B * 7, 6) * 0.08;
  const fx = 0.5, fy = 0.555;
  const [vx, vy, vw, vh] = VIEW;
  const cx = vx + vw * (fx + 0 * zoom), cy = vy + vh * (fy + (0.5 - fy) * zoom);
  const rect = [cx - fx * vw * s, cy - fy * vh * s, vw * s, vh * s];
  E.renderer.setRenderTarget(null); E.renderer.setClearColor(0x060b16, 1); E.renderer.clear();
  E.renderView(view, rect, [parcel]);
  E.renderer.setClearColor(0x060b16, 1);
  const hw = 0.23, hh = 0.25, x0 = 0.385, y0 = 0.43;
  E.drawView(view, { split: split > 1.03 ? 2 : split, belt: 0, hot: box > 0 ? [x0, y0, hw * box, hh * box] : null });

  g.fillStyle = "#060b16"; g.fillRect(0, 0, W, H);
  g.save(); g.beginPath(); g.rect(vx, vy, vw, vh); g.clip(); g.drawImage(E.glc, 0, 0);
  if (box > 0) {
    const bx = rect[0] + x0 * rect[2], by = rect[1] + y0 * rect[3], bw = hw * rect[2] * box, bh = hh * rect[3] * box;
    g.strokeStyle = t > B * 8 ? RED : AMBER; g.lineWidth = 7; g.strokeRect(bx, by, bw, bh);
  }
  g.restore();
  g.fillStyle = "#24344f"; g.fillRect(0, vy - 4, W, 4); g.fillRect(0, vy + vh, W, 4);

  text("What's really inside", 540, 215, 82, INK);
  text("that free AI skill?", 540, 312, 82, INK);
  const state = t < B * 4 ? ["SCANNING", PALE] : t < B * 8 ? ["REVIEW", AMBER] : ["REFUSED", RED];
  g.fillStyle = state[1]; g.beginPath(); g.arc(72, 415, 13, 0, 7); g.fill();
  text(state[0], 104, 429, 40, state[1], { font: MONO, weight: 700, align: "left" });
  text("ITEM 0417", 1010, 429, 34, DIM, { font: MONO, weight: 400, align: "right" });
  [["ORGANIC", "rgb(255,133,26)"], ["MIXED", "rgb(115,235,51)"], ["METAL", "rgb(70,140,255)"]].forEach(([n, c], i) => {
    g.fillStyle = c; g.fillRect(72 + i * 330, 1466, 34, 34); text(n, 120 + i * 330, 1496, 32, DIM, { font: MONO, weight: 400, align: "left" });
  });
  if (t > B * 6.6) text("Your passwords and keys", 540, 1602, 62, AMBER, { a: seg(t, B * 6.6, B * 7) });
  if (t > B * 8) {
    const k = pop(t, B * 8);
    g.save(); g.translate(540, 1712); g.rotate(-0.035); g.scale(1.5 - 0.5 * k, 1.5 - 0.5 * k); g.globalAlpha = Math.min(1, k * 1.5);
    g.strokeStyle = RED; g.lineWidth = 9; g.strokeRect(-390, -66, 780, 132); g.fillStyle = "rgba(255,74,64,.14)"; g.fillRect(-390, -66, 780, 132);
    text("DO NOT INSTALL", 0, 30, 84, RED); g.restore();
  }
};
await document.fonts.ready;
window.render(0);
window.READY = true;
