import { act, api, btn, check, closeDialog, empty, field, h, named, openDialog, plain, select, tag } from "./core.js";

let filter = "";
const values = (form) => Object.fromEntries(new FormData(form));
const options = (list) => Object.fromEntries(list.map((c) => [c.id, c.name]));

function generate(channels) {
  const form = h("form", { class: "stack", onsubmit: act(async () => {
    const v = values(form);
    await api("/ideas/generate", "POST", { channel_id: +v.channel_id, count: +v.count, topic: v.topic, trends: !!v.trends });
    closeDialog();
  }, "Finding ideas") },
    field("Channel", select("channel_id", options(channels), filter)),
    field("Focus (optional)", h("input", { name: "topic", placeholder: "e.g. disasters caused by a single typo" })),
    field("How many", h("input", { name: "count", type: "number", min: 1, max: 20, value: 8 })),
    check("Check today's trends", h("input", { type: "checkbox", name: "trends" }), "From Wikipedia's most-read list and Hacker News. News channels always search the web, and watched Instagram accounts are always checked."),
    h("div", {}, h("button", { class: "main" }, "Find ideas")));
  openDialog("Find ideas", form);
}

function edit(channels, idea) {
  const form = h("form", { class: "stack", onsubmit: act(async () => {
    const v = values(form);
    idea ? await api(`/ideas/${idea.id}`, "PATCH", v) : await api("/ideas", "POST", { ...v, channel_id: +v.channel_id });
    closeDialog();
  }, "Saved") },
    !idea && field("Channel", select("channel_id", options(channels), filter)),
    field("Title", h("input", { name: "title", required: true, maxlength: 200, value: idea?.title || "" })),
    field("Opening line", h("textarea", { name: "hook", value: idea?.hook || "" })),
    field("Angle", h("textarea", { name: "angle", value: idea?.angle || "" }), "What makes this take different."),
    h("div", {}, h("button", { class: "main" }, "Save")));
  openDialog(idea ? "Edit idea" : "Add your own idea", form);
}

export default {
  load: async () => {
    const [data, channels] = await Promise.all([api("/ideas"), api("/channels")]);
    return { ...data, channels: channels.filter((c) => c.kind === "narrated"), all: channels };
  },
  render: ({ ideas, generating, channels, all }) => {
    if (!channels.length) return h("div", { class: "stack" }, h("h1", {}, "Ideas"), h("div", { class: "list" }, empty("Ideas belong to narrated channels. Create one first.", h("a", { class: "button", href: "#/channels/new" }, "Create a channel"))));
    const pick = select("", { "": "All channels", ...options(channels) }, filter);
    const list = h("div", { class: "list" });
    const fill = () => {
      const rows = ideas.filter((i) => !filter || i.channel_id === +filter);
      list.replaceChildren(...(rows.length ? rows.map((i) => h("div", { class: "item idea" },
        h("div", { class: "num soft", title: "Expected strength out of 100" }, String(i.score)),
        h("div", { class: "grow stack tight" }, h("div", { class: "title" }, i.title), i.hook && h("div", {}, `“${i.hook}”`), i.angle && h("div", { class: "small soft" }, i.angle),
          i.sources?.length > 0 && h("div", { class: "small soft" }, "Sources: ", i.sources.map((s, n) => [n > 0 && ", ", h("a", { href: s.url, target: "_blank", rel: "noopener" }, s.title), ` (${s.date})`])),
          h("div", { class: "row small soft" }, named(all, i.channel_id), i.origin === "demo" && tag("", "Placeholder"), i.status === "approved" && tag("approved", "Queued for autopilot"))),
        h("div", { class: "row" }, btn("Make short", () => api(`/ideas/${i.id}/video`, "POST", { format: "short" }), "Writing the script", "main"),
          all.find((c) => c.id === i.channel_id)?.platform === "youtube" && btn("Make long video", () => api(`/ideas/${i.id}/video`, "POST", { format: "long" }), "Writing the long script"),
          i.status === "new" && btn("Queue", () => api(`/ideas/${i.id}`, "PATCH", { status: "approved" }), "Autopilot can use this idea"),
          plain("Edit", () => edit(channels, i)), btn("Drop", () => api(`/ideas/${i.id}`, "PATCH", { status: "archived" })))))
        : [empty("No ideas waiting. Find some, or add your own.")]));
    };
    pick.addEventListener("change", () => { filter = pick.value; fill(); pick.blur(); });
    fill();
    return h("div", {}, h("div", { class: "head" }, h("h1", {}, "Ideas"),
      h("div", { class: "row" }, h("div", {}, pick), plain("Add your own", () => edit(channels)), plain("Find ideas", () => generate(channels), "main"))),
      generating.length > 0 && h("div", { class: "note", style: "margin-bottom:14px" }, `Finding ideas for ${generating.map((id) => named(all, id)).join(", ")}…`), list);
  },
};
