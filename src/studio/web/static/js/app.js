import { closeDialog, h, onRefresh } from "./core.js";
import today from "./today.js";
import ideas from "./ideas.js";
import videos from "./videos.js";
import video from "./video.js";
import review from "./review.js";
import footage from "./footage.js";
import calendar from "./calendar.js";
import channels from "./channels.js";
import accounts from "./accounts.js";

const views = { "": today, ideas, review, videos, video, footage, calendar, channels, accounts };
const main = document.getElementById("main");
let current = 0, shown = "", route = null;

// A view is { load(param) -> data, render(data, param) -> element }.
async function draw(force = false) {
  const [path] = location.hash.replace(/^#\/?/, "").split("?");
  const [name, param] = path.split("/");
  const view = views[name] || today, ticket = ++current, moved = route !== path;
  let data;
  try {
    data = await view.load(param);
  } catch (e) {
    if (ticket === current && (moved || force || !main.hasChildNodes())) {
      main.replaceChildren(h("div", { class: "note bad" }, e.message));
      shown = "";
    }
    return;
  }
  if (ticket !== current) return;
  const print = JSON.stringify(data);
  if (!moved && !force && (print === shown || busy())) return;
  shown = print;
  route = path;
  main.replaceChildren(view.render(data, param));
  if (moved) {
    window.scrollTo(0, 0);
    for (const a of document.querySelectorAll("nav [data-view]")) {
      const on = a.dataset.view === (name === "video" ? "videos" : name);
      a.classList.toggle("on", on);
      on ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current");
    }
  }
}

// Never redraw under someone who is typing, watching or choosing.
const busy = () =>
  main.querySelector("[data-dirty]") || document.querySelector("dialog[open]") ||
  main.contains(document.activeElement) && document.activeElement.matches("input,textarea,select") ||
  [...main.querySelectorAll("video")].some((v) => !v.paused);

main.addEventListener("input", (e) => e.target.closest("form")?.setAttribute("data-dirty", ""));
window.addEventListener("hashchange", () => { closeDialog(); draw(); });
onRefresh(draw);
draw();
setInterval(() => document.hidden || draw(), 4000);
