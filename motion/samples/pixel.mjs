// PixelFX sample: a knight deletes the malware.  Usage: node pixel.mjs out.mp4
import { spawn } from "node:child_process";
import * as px from "../../vendor/pixelfx/src/core/index.js";
import * as combo from "../../vendor/pixelfx/src/fx/moves/sword-combo.js";
import * as skull from "../../vendor/pixelfx/src/fx/critters/flying-skull.js";
import * as boom from "../../vendor/pixelfx/src/fx/explosions/small-explosion.js";
import * as confetti from "../../vendor/pixelfx/src/fx/ui/confetti.js";

const W = 180, H = 320, K = 6, FPS = 30, BEAT = 60 / 123, FRAMES = 180, FLOOR = 222, SX = 146;
const DT = 1 / 60;
const c = (h) => px.hex(h);

// a dry run finds when each blow really lands, freezes included, so the last one can sit on beat 6
const landed = [];
{
  const dry = px.createAct(combo, { x: 30, y: FLOOR });
  let clock = 0;
  dry.onHit = () => landed.push(clock);
  for (; clock < 5; clock += DT) dry.update(DT);
}
const last = landed.at(-1), start = BEAT * 6 - last;

const act = px.createAct(combo, { x: 30, y: FLOOR });
const enemy = px.createFx(skull, { x: SX, y: FLOOR, flip: true, hover: 34 });
const blast = px.createFx(boom, { x: SX - 4, y: FLOOR - 30 });
const party = px.createFx(confetti, { x: 90, y: 150 });
let hits = 0, flash = 0;
act.onHit = () => { hits += 1; flash = 0.12; };

const bg = px.backdrop("sky", W, H);
const stone = px.backdrop("ground", W, H, FLOOR);
for (let i = FLOOR * W; i < bg.length; i++) bg[i] = stone[i];

const ff = spawn("ffmpeg", ["-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", `${W}x${H}`, "-r", `${FPS}`, "-i", "-",
  "-vf", `scale=${W * K}:${H * K}:flags=neighbor`, "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p", process.argv[2]], { stdio: ["pipe", "inherit", "inherit"] });

const frame = px.createFrame(W, H), rgba = Buffer.alloc(W * H * 4), moved = Buffer.alloc(W * H * 4);
const pop = (t, at) => Math.max(0, 1 - (t - at) / 0.13);
for (let f = 0; f < FRAMES; f++) {
  const t = f / FPS, dead = hits >= landed.length;
  for (let i = 0; i < 2; i++) {
    if (t >= start) act.update(DT);
    if (!act.frozen) (dead ? blast : enemy).update(DT);
    if (t > BEAT * 8) party.update(DT);
    flash = Math.max(0, flash - DT);
  }
  px.clearFrame(frame);
  const p = px.painterFor(frame);
  p.place(0, 0);
  const text = (s, y, color, o = {}) => p.text(s, 90, y, c(color), { font: "big", align: "center", scale: 2, outline: c("#0b0a10"), ...o });
  if (!dead) enemy.draw(frame);
  act.draw(frame, { target: false });
  if (dead) blast.draw(frame);
  if (t > BEAT * 8) party.draw(frame);
  p.place(0, 0);
  text("HOW TO BEAT", 38, "#ffffff");
  if (t > BEAT) text("A BAD SKILL", 57 - Math.round(pop(t, BEAT) * 6), "#ff4d5e");
  if (!dead) {
    const life = 1 - hits / landed.length;
    p.text("MALWARE", SX, FLOOR - 82, c(flash ? "#ffffff" : "#ffb93b"), { align: "center", outline: c("#0b0a10") });
    p.rect(SX - 21, FLOOR - 74, 42, 6, c("#0b0a10"));
    p.rect(SX - 20, FLOOR - 73, Math.round(40 * life), 4, c(flash ? "#ffffff" : "#ff2f45"));
    if (t < start) text(t % 0.5 < 0.32 ? "FIGHT!" : "", 118, "#ffe26b");
  }
  if (t > BEAT * 7) text("DELETED", 104 - Math.round(pop(t, BEAT * 7) * 14), "#6dff9c", { scale: 3 });
  if (t > BEAT * 8) text("THEN CHANGE", 252, "#ffffff");
  if (t > BEAT * 9) text("YOUR KEYS", 271 - Math.round(pop(t, BEAT * 9) * 6), "#ffe26b");
  px.composite(frame, rgba, bg);
  const [dx, dy] = act.shake;
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    const sx = Math.min(W - 1, Math.max(0, x - dx)), sy = Math.min(H - 1, Math.max(0, y - dy));
    rgba.copy(moved, (y * W + x) * 4, (sy * W + sx) * 4, (sy * W + sx) * 4 + 4);
  }
  if (!ff.stdin.write(Buffer.from(moved))) await new Promise((r) => ff.stdin.once("drain", r));
}
ff.stdin.end();
process.exitCode = await new Promise((r) => ff.on("close", r));
