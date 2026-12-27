// Small DOM and API helpers. Text always goes in as text nodes, so content can never become markup.
export function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key === "class") el.className = value;
    else if (["value", "checked", "disabled", "selected"].includes(key)) el[key] = value;
    else el.setAttribute(key, value === true ? "" : value);
  }
  el.append(...children.flat(3).filter((c) => c !== null && c !== undefined && c !== false));
  return el;
}

export async function api(path, method = "GET", body) {
  const form = body instanceof FormData;
  const headers = { "x-studio": "1", ...(body && !form ? { "content-type": "application/json" } : {}) };
  let reply;
  try {
    reply = await fetch("/api" + path, { method, headers, body: form ? body : body && JSON.stringify(body) });
  } catch {
    throw new Error("The studio is not running. Start it with: uv run studio up");
  }
  const data = await reply.json().catch(() => ({}));
  if (reply.ok) return data;
  const detail = Array.isArray(data.detail)
    ? data.detail.map((d) => `${d.loc.slice(1).join(" ")}: ${d.msg}`).join("; ")
    : data.detail;
  throw new Error(data.error || detail || `Something went wrong (${reply.status}).`);
}

export function toast(message, kind = "good") {
  const el = h("div", { class: `note ${kind}` }, message);
  document.getElementById("toasts").append(el);
  setTimeout(() => el.remove(), kind === "bad" ? 9000 : 4000);
}

let refresh = () => {};
export const onRefresh = (fn) => (refresh = fn);
export const reload = () => refresh(true);

// Wraps a click: disables the button, reports errors, refreshes the page.
export const act = (fn, done) => async (event) => {
  event?.preventDefault?.();
  const button = event?.submitter || event?.currentTarget;
  if (button) button.disabled = true;
  try {
    const result = await fn();
    if (result === false) return;
    if (done) toast(done);
    await refresh(true);
  } catch (e) {
    toast(e.message, "bad");
  } finally {
    if (button) button.disabled = false;
  }
};

export const btn = (label, fn, done, cls = "") => h("button", { type: "button", class: cls, onclick: act(fn, done) }, label);
export const plain = (label, onclick, cls = "") => h("button", { type: "button", class: cls, onclick }, label);

const dialog = document.getElementById("dialog");
export function openDialog(title, ...content) {
  dialog.replaceChildren(
    h("div", { class: "stack" }, h("div", { class: "row between" }, h("h2", {}, title), plain("Close", closeDialog)), content),
  );
  dialog.showModal();
}
export const closeDialog = () => dialog.close();
dialog.addEventListener("close", () => dialog.querySelector("video")?.pause());

export function confirmThen(question, label, fn, done) {
  return () =>
    openDialog(question, h("div", { class: "row" }, btn(label, async () => { await fn(); closeDialog(); }, done, "main"), plain("Keep it", closeDialog)));
}

export const field = (label, input, hint) => h("label", { class: "field" }, label, input, hint && h("span", { class: "hint" }, hint));
export const check = (label, input, hint) => h("label", { class: "check" }, input, h("span", {}, label, hint && h("span", { class: "hint" }, h("br"), hint)));
export const select = (name, options, value) =>
  h("select", { name }, Object.entries(options).map(([v, text]) => h("option", { value: v, selected: String(value) === v }, text)));
export const empty = (text, ...more) => h("div", { class: "empty" }, h("p", {}, text), more);

const day = { weekday: "short", day: "numeric", month: "short" };
export const time = (t) => new Date(t * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
export const when = (t) => {
  if (!t) return "";
  const date = new Date(t * 1000), now = new Date();
  const label = date.toDateString() === now.toDateString() ? "Today" : date.toLocaleDateString([], day);
  return `${label}, ${time(t)}`;
};
export const length = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
export const localInput = (t) => {
  const d = new Date(t * 1000);
  return new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
};

export const STATUS = {
  draft: ["Draft", ""], scripting: ["Writing script", ""], script_review: ["Check script", "warn"],
  producing: ["In production", ""], review: ["Ready to review", "warn"], approved: ["Approved", "good"],
  rejected: ["Rejected", ""], failed: ["Failed", "bad"], scheduled: ["Scheduled", ""], publishing: ["Posting", ""],
  published: ["Posted", "good"], missed: ["Missed", "bad"], cancelled: ["Cancelled", ""],
  queued: ["Waiting", ""], running: ["Running", ""], working: ["Analysing", ""], ready: ["Ready", "good"], done: ["Done", "good"],
  ok: ["Connected", "good"], expired: ["Sign in again", "bad"], new: ["New", ""],
};
export const tag = (status, text) => h("span", { class: `tag ${STATUS[status]?.[1] ?? ""}` }, text || STATUS[status]?.[0] || status);
export const thumb = (v) =>
  v.has_file ? h("img", { class: `thumb ${v.format === "long" ? "wide" : ""}`, src: `/media/thumbs/${v.id}?v=${v.stamp}`, alt: "" })
    : h("div", { class: `thumb blank ${v.format === "long" ? "wide" : ""} ${["scripting", "producing"].includes(v.status) ? "busy" : ""}` });

export const platformName = { youtube: "YouTube", instagram: "Instagram" };
export const named = (channels, id) => channels.find((c) => c.id === id)?.name || "Archived channel";
