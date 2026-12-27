import { api, btn, closeDialog, field, h, localInput, named, openDialog, plain, STATUS, time } from "./core.js";

let offset = 0;
const monday = () => {
  const d = new Date();
  d.setHours(0, 0, 0, 0);
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7) + offset * 7);
  return d;
};
const plus = (d, n) => { const x = new Date(d); x.setDate(x.getDate() + n); return x; };

function open(p, channels) {
  const at = h("input", { type: "datetime-local", value: localInput(p.scheduled_at) });
  const movable = ["scheduled", "failed", "missed"].includes(p.status);
  openDialog(p.title, h("p", { class: "soft" }, `${named(channels, p.channel_id)}. ${STATUS[p.status][0]}${p.mode === "sandbox" ? " in sandbox" : ""}. ${p.error || p.note}`),
    movable && field("Posting time", at),
    h("div", { class: "row" }, movable && [
      btn("Move", async () => { if (!at.value) throw new Error("Pick a time."); await api(`/posts/${p.id}/reschedule`, "POST", { at: new Date(at.value) / 1000 }); closeDialog(); }, "Moved", "main"),
      btn("Cancel post", async () => { await api(`/posts/${p.id}/cancel`, "POST"); closeDialog(); }, "Cancelled", "danger")],
      h("a", { class: "button", href: `#/video/${p.video_id}`, onclick: closeDialog }, "Open video")));
}

export default {
  load: async () => {
    const from = monday();
    const [posts, channels] = await Promise.all([api(`/posts?start=${from / 1000}&end=${plus(from, 7) / 1000}`), api("/channels")]);
    return { posts, channels, from: +from };
  },
  render: ({ posts, channels, from }) => {
    const step = (n) => () => { offset = n === 0 ? 0 : offset + n; window.dispatchEvent(new Event("hashchange")); };
    const start = new Date(from);
    return h("div", {},
      h("div", { class: "head" }, h("div", {}, h("h1", {}, "Calendar"), h("p", { class: "soft" }, `Week of ${start.toLocaleDateString([], { day: "numeric", month: "long" })}, in your local time`)),
        h("div", { class: "row" }, plain("Previous", step(-1)), plain("This week", step(0)), plain("Next", step(1)))),
      h("div", { class: "week" }, [0, 1, 2, 3, 4, 5, 6].map((n) => {
        const d = plus(start, n), end = plus(start, n + 1);
        return h("div", { class: `day ${d.toDateString() === new Date().toDateString() ? "today" : ""}` },
          h("div", { class: "date" }, d.toLocaleDateString([], { weekday: "short", day: "numeric" })),
          posts.filter((p) => p.scheduled_at * 1000 >= d && p.scheduled_at * 1000 < end).map((p) =>
            h("button", { type: "button", class: `slot ${STATUS[p.status][1]}`, onclick: () => open(p, channels) }, h("b", { class: "num" }, time(p.scheduled_at)), ` ${named(channels, p.channel_id)}`, h("br"), p.title)));
      })));
  },
};
