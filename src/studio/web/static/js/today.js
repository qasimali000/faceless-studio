import { api, btn, empty, h, named, STATUS, tag, thumb, when } from "./core.js";

const why = (v) => v.error || (v.status === "script_review" ? "Read the script, then send it to production" : v.checks.length ? v.checks[0].message : "Watch it, then approve");

export default {
  load: async () => {
    const [o, channels, system] = await Promise.all([api("/overview"), api("/channels"), api("/system")]);
    return { o, channels, stalled: system.workers_stalled, writer: system.writer, expired: system.connections.filter((c) => c.status !== "ok") };
  },
  render: ({ o, channels, stalled, writer, expired }) => {
    if (!channels.length)
      return h("div", { class: "stack" }, h("h1", {}, "Set up your first channel"),
        h("div", { class: "panel stack" },
          h("p", {}, "A channel holds a niche, a voice, a look and posting times. Create one per YouTube channel or Instagram profile."),
          h("p", { class: "soft" }, "It starts in sandbox mode: everything runs except the real upload, so nothing can go public by accident."),
          h("div", { class: "row" }, h("a", { class: "button main", href: "#/channels/new" }, "Create a channel"))));
    const waiting = o.attention.length + o.problems.length + expired.length;
    const video = (v) => h("a", { class: "item", href: `#/video/${v.id}` }, thumb(v),
      h("div", { class: "grow" }, h("div", { class: "title" }, v.title), h("div", { class: "small soft" }, `${named(channels, v.channel_id)}. ${v.stage || why(v)}`)), tag(v.status));
    const post = (p) => h("a", { class: "item", href: `#/video/${p.video_id}` },
      h("div", { class: "grow" }, h("div", { class: "title" }, p.title), h("div", { class: "small soft" }, `${named(channels, p.channel_id)}, ${when(p.published_at || p.scheduled_at)}`)),
      p.mode === "sandbox" ? tag("", "Sandbox") : tag(p.status));
    return h("div", { class: "stack wide" },
      h("div", {}, h("h1", {}, waiting ? `${waiting} ${waiting === 1 ? "thing needs" : "things need"} you` : "Nothing needs you right now"),
        h("div", { class: "facts soft", style: "margin-top:10px" },
          [[o.counts.scheduled, "scheduled"], [o.counts.posted_week, "posted this week"], [o.counts.sandbox_week, "sandbox runs this week"], [o.counts.channels, "channels"]]
            .map(([n, label]) => h("span", {}, h("b", { class: "num" }, String(n)), label)))),
      stalled && h("div", { class: "note bad" }, "Work is queued but nothing is processing it. Start everything with: uv run studio up"),
      writer === "demo" && h("div", { class: "note warn" }, "Neither Claude nor Gemini is connected, so ideas and scripts are placeholders. ", h("a", { href: "#/accounts" }, "See how to connect one")),
      h("div", { class: "two" },
        h("section", { class: "stack" }, h("div", { class: "row between" }, h("h2", {}, "Needs you"), o.attention.filter((v) => v.status === "review").length > 1 && h("a", { href: "#/review" }, "Approve several at once")),
          h("div", { class: "list" },
            expired.map((c) => h("a", { class: "item", href: "#/accounts" }, h("div", { class: "grow title" }, `${c.label} is signed out`), tag("expired"))),
            o.problems.map((p) => h("div", { class: "item" },
              h("div", { class: "grow" }, h("a", { class: "title", href: `#/video/${p.video_id}` }, p.title), h("div", { class: "small soft" }, `${named(channels, p.channel_id)}. ${p.error}`)),
              h("div", { class: "row" }, tag(p.status), btn("Next free slot", () => api(`/posts/${p.id}/reschedule`, "POST", {}), "Rescheduled"), btn("Dismiss", () => api(`/posts/${p.id}/cancel`, "POST"))))),
            o.attention.map(video), !waiting && empty("Finished videos and scripts to check will show up here."))),
        h("div", { class: "stack wide" },
          o.working.length > 0 && h("section", { class: "stack" }, h("h2", {}, "Being made"), h("div", { class: "list" }, o.working.map(video))),
          h("section", { class: "stack" }, h("h2", {}, "Going out next"), h("div", { class: "list" }, o.upcoming.length ? o.upcoming.map(post) : empty("Nothing is scheduled."))),
          o.recent.length > 0 && h("section", { class: "stack" }, h("h2", {}, "Recently posted"), h("div", { class: "list" }, o.recent.map(post))))));
  },
};
