// Screenshots public web pages and records where each word sits.  Usage: node capture.mjs job.json
// Pages are untrusted: a throwaway profile, and no request may reach this computer or the local network.
import { ensureBrowser } from "@remotion/renderer";
import { spawn } from "node:child_process";
import { lookup } from "node:dns/promises";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { BlockList, isIP } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";

const WIDTH = 460, SCALE = 2, TALLEST = 8000;  // narrow, so the text is large on a phone
const job = JSON.parse(readFileSync(process.argv[2], "utf8"));

const blocked = new BlockList();
for (const [net, bits] of [["0.0.0.0", 8], ["10.0.0.0", 8], ["100.64.0.0", 10], ["127.0.0.0", 8], ["169.254.0.0", 16],
  ["172.16.0.0", 12], ["192.168.0.0", 16], ["198.18.0.0", 15], ["224.0.0.0", 3]]) blocked.addSubnet(net, bits);
for (const [net, bits] of [["::", 127], ["fc00::", 7], ["fe80::", 10], ["ff00::", 8]])
  blocked.addSubnet(net, bits, "ipv6");

const known = new Map();
const allowed = async (url) => {
  const { protocol, hostname } = new URL(url);
  if (protocol === "data:" || protocol === "blob:") return true;
  if (protocol !== "http:" && protocol !== "https:") return false;
  const host = hostname.replace(/^\[|\]$/g, "");
  if (!known.has(host)) {
    known.set(host, (isIP(host) ? Promise.resolve([{ address: host, family: isIP(host) }]) : lookup(host, { all: true }))
      .then((all) => all.every((a) => !blocked.check(a.address, a.family === 6 ? "ipv6" : "ipv4")))
      .catch(() => false));
  }
  return known.get(host);
};

const { path: chrome } = await ensureBrowser();
const profile = mkdtempSync(join(tmpdir(), "capture-"));
const browser = spawn(chrome, ["--headless", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "--no-first-run",
  "--hide-scrollbars", "--mute-audio", "about:blank"], { stdio: ["ignore", "ignore", "pipe"] });

const address = await new Promise((resolve, reject) => {
  let seen = "";
  const timer = setTimeout(() => reject(new Error("The browser did not start.")), 30000);
  browser.stderr.on("data", (d) => {
    seen += d;
    const found = /DevTools listening on (ws:\S+)/.exec(seen);
    if (found) { clearTimeout(timer); resolve(found[1]); }
  });
});

const socket = new WebSocket(address);
await new Promise((resolve, reject) => { socket.onopen = resolve; socket.onerror = reject; });
let next = 0;
const waiting = new Map(), listeners = new Set();
socket.onmessage = ({ data }) => {
  const message = JSON.parse(data);
  if (message.id) {
    const { resolve, reject } = waiting.get(message.id);
    waiting.delete(message.id);
    message.error ? reject(new Error(message.error.message)) : resolve(message.result);
  } else listeners.forEach((f) => f(message));
};
const send = (method, params = {}, sessionId) => new Promise((resolve, reject) => {
  waiting.set(++next, { resolve, reject });
  socket.send(JSON.stringify({ id: next, method, params, sessionId }));
  setTimeout(() => reject(new Error(`${method} took too long`)), 45000).unref();
});
const pause = (ms) => new Promise((r) => setTimeout(r, ms));

// Runs inside the page: clears floating banners, then lists every visible word with its box.
const READ = `(() => {
  const banner = /cookie|consent|onetrust|usercentrics|gdpr|privacy-?(banner|choices|popup)|newsletter|subscribe-?(modal|popup)/i;
  for (const el of document.querySelectorAll("*")) {
    if (el === document.body || el === document.documentElement) continue;
    const p = getComputedStyle(el).position, name = el.tagName + " " + el.id + " " + el.getAttribute("class");
    const tall = el.getBoundingClientRect().height > 2000;  // never hide the article over a class name
    if (p === "fixed" || p === "sticky" || (banner.test(name) && !tall)) el.style.setProperty("display", "none", "important");
  }
  document.documentElement.style.overflow = "visible";
  document.body.style.overflow = "visible";
  const words = [], walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT), range = document.createRange();
  for (let node = walk.nextNode(); node && words.length < 6000; node = walk.nextNode()) {
    if (["SCRIPT", "STYLE", "NOSCRIPT"].includes(node.parentElement?.tagName)) continue;
    for (const m of node.data.matchAll(/\\S+/g)) {
      range.setStart(node, m.index); range.setEnd(node, m.index + m[0].length);
      const r = range.getBoundingClientRect();
      if (r.width > 0 && r.height > 0 && r.left >= 0 && r.right <= ${WIDTH + 4} && r.bottom + scrollY <= ${TALLEST})
        words.push([m[0], r.left * ${SCALE}, (r.top + scrollY) * ${SCALE}, r.width * ${SCALE}, r.height * ${SCALE}]);
    }
  }
  return { title: document.title, height: Math.min(document.documentElement.scrollHeight, ${TALLEST}), words };
})()`;

const capture = async ({ url, png, json }) => {
  if (!(await allowed(url))) throw new Error("Not a public web address.");
  const { targetId } = await send("Target.createTarget", { url: "about:blank" });
  const { sessionId } = await send("Target.attachToTarget", { targetId, flatten: true });
  let status = 0, loaded = false;
  const listen = async (m) => {
    if (m.sessionId !== sessionId) return;
    if (m.method === "Fetch.requestPaused") {
      const { requestId, request } = m.params;
      const ok = await allowed(request.url).catch(() => false);
      send(ok ? "Fetch.continueRequest" : "Fetch.failRequest",
        ok ? { requestId } : { requestId, errorReason: "AccessDenied" }, sessionId).catch(() => {});
    }
    if (m.method === "Network.responseReceived" && m.params.type === "Document" && !status) status = m.params.response.status;
    if (m.method === "Page.loadEventFired") loaded = true;
  };
  listeners.add(listen);
  try {
    await send("Fetch.enable", { patterns: [{ urlPattern: "*" }] }, sessionId);
    await send("Network.enable", {}, sessionId);
    await send("Page.enable", {}, sessionId);
    await send("Emulation.setDeviceMetricsOverride", { width: WIDTH, height: 960, deviceScaleFactor: SCALE, mobile: true }, sessionId);
    await send("Page.navigate", { url }, sessionId);
    for (let i = 0; i < 60 && !loaded; i++) await pause(500);
    for (let y = 0; y < TALLEST; y += 900) {  // wakes pictures that load on scroll
      await send("Runtime.evaluate", { expression: `scrollTo(0, ${y})` }, sessionId);
      await pause(120);
    }
    await send("Runtime.evaluate", { expression: "scrollTo(0, 0)" }, sessionId);
    await pause(1500);
    const { result } = await send("Runtime.evaluate", { expression: READ, returnByValue: true }, sessionId);
    const page = result.value;
    if (status >= 400 || !page || page.words.length < 40) throw new Error(`Nothing readable (status ${status}).`);
    const shot = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: true,
      clip: { x: 0, y: 0, width: WIDTH, height: page.height, scale: 1 } }, sessionId);
    writeFileSync(png, Buffer.from(shot.data, "base64"));
    writeFileSync(json, JSON.stringify({ url, title: page.title, words: page.words }));
  } finally {
    listeners.delete(listen);
    await send("Target.closeTarget", { targetId }).catch(() => {});
  }
};

try {
  for (const page of job.pages) await capture(page).catch((e) => console.error(`${page.url}: ${e.message}`));
} finally {
  socket.close();
  browser.kill();
  await pause(500);
  rmSync(profile, { recursive: true, force: true });
}
process.exit(0);
