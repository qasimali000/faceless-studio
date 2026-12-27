import { api, btn, confirmThen, empty, h, when } from "./core.js";

const bytes = (text) => Uint8Array.from(atob(text.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(text.length / 4) * 4, "=")), (c) => c.charCodeAt(0));
const apple = /iPhone|iPad/.test(navigator.userAgent);
const possible = () => "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;

async function turnOn(key) {
  // Asked first, straight from the tap: phones ignore the question if anything slow comes before it.
  if ((await Notification.requestPermission()) !== "granted") throw new Error("Alerts are blocked for this site. Allow notifications in the phone's or browser's settings, then try again.");
  await navigator.serviceWorker.register("/sw.js");
  const worker = await navigator.serviceWorker.ready;
  await (await worker.pushManager.getSubscription())?.unsubscribe();
  const made = (await worker.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: bytes(key) })).toJSON();
  await api("/alerts", "POST", { endpoint: made.endpoint, ...made.keys });
  await api("/alerts/test", "POST");
}

export const alertsPanel = ({ key, devices }) => h("section", { class: "stack" },
  h("div", {}, h("h2", {}, "Phone alerts"), h("p", { class: "small soft" }, "One alert when videos or scripts are waiting for you. Tapping it opens them. Turn this on from the phone itself.")),
  h("div", { class: "list" },
    devices.length ? devices.map((d) => h("div", { class: "item" }, h("div", { class: "grow" }, h("div", { class: "title" }, d.label), h("div", { class: "small soft" }, `On since ${when(d.created_at)}`)),
      h("button", { type: "button", onclick: confirmThen(`Stop alerts on ${d.label}?`, "Stop alerts", () => api(`/alerts/${d.id}/remove`, "POST"), "Alerts stopped") }, "Remove"))) : empty("No device gets alerts yet.")),
  possible()
    ? h("div", { class: "row" }, btn("Turn on alerts on this device", () => turnOn(key), "Alerts are on. A test is on its way.", devices.length ? "" : "main"), devices.length > 0 && btn("Send a test", () => api("/alerts/test", "POST"), "Test sent"))
    : h("div", { class: "note warn" }, apple ? "On iPhone: open this page in Safari, tap Share, then Add to Home Screen. Open Studio from the new icon and come back here." : "This browser cannot show alerts. Open the studio through its Tailscale address in Chrome."));
