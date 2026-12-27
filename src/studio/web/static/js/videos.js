import { api, empty, h, length, named, tag, thumb, when } from "./core.js";

const groups = {
  open: ["In progress", (v) => !["approved", "rejected"].includes(v.status)],
  approved: ["Approved", (v) => v.status === "approved"],
  rejected: ["Rejected", (v) => v.status === "rejected"],
};
let show = "open";

export default {
  load: async () => { const [videos, channels] = await Promise.all([api("/videos"), api("/channels")]); return { videos, channels }; },
  render: ({ videos, channels }) => {
    const list = h("div", { class: "list" }), tabs = h("div", { class: "days", role: "group", "aria-label": "Filter" });
    const place = (v) => {
      const live = v.posts.filter((p) => p.status !== "cancelled");
      if (!live.length) return v.status === "approved" ? "not scheduled yet" : "";
      const next = live.find((p) => p.status === "scheduled");
      return next ? `goes out ${when(next.scheduled_at)}` : `${live.filter((p) => p.status === "published").length} posted`;
    };
    const fill = () => {
      const rows = videos.filter(groups[show][1]);
      list.replaceChildren(...(rows.length ? rows.map((v) => h("a", { class: "item", href: `#/video/${v.id}` }, thumb(v),
        h("div", { class: "grow" }, h("div", { class: "title" }, v.title),
          h("div", { class: "small soft" }, [named(channels, v.channel_id), v.format === "long" && "Long video", v.duration ? length(v.duration) : "", v.stage || v.error || place(v)].filter(Boolean).join(" · "))),
        tag(v.status))) : [empty(show === "open" ? "Nothing in progress. Start from an idea or a moment in your footage." : "Nothing here.")]));
    };
    for (const [key, [label, test]] of Object.entries(groups))
      tabs.append(h("label", {}, h("input", { type: "radio", name: "show", checked: key === show, onchange: () => { show = key; fill(); } }), `${label} (${videos.filter(test).length})`));
    fill();
    return h("div", {}, h("div", { class: "head" }, h("h1", {}, "Videos"), tabs), list);
  },
};
