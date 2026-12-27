import { act, api, btn, closeDialog, empty, field, h, length, openDialog, plain, select, tag, toast } from "./core.js";

function add(rights) {
  const file = h("input", { type: "file", name: "file", accept: "video/*,.mkv" });
  const path = h("input", { name: "path", placeholder: "/Users/you/Movies/podcast.mp4" });
  const form = h("form", { class: "stack", onsubmit: act(async () => {
    const data = new FormData(form);
    if (path.value.trim()) await api("/sources/path", "POST", Object.fromEntries([...data].filter(([k]) => k !== "file")));
    else if (file.files.length) { data.delete("path"); toast("Uploading…"); await api("/sources/upload", "POST", data); }
    else throw new Error("Choose a file or enter its path.");
    closeDialog();
  }, "Added. Finding the best moments") },
    field("Name", h("input", { name: "title", required: true, maxlength: 200 })),
    field("Path on this computer", path, "Best for long recordings: nothing is copied."),
    field("Or upload a file", file),
    field("Why can you use it?", select("rights", { "": "Choose one", ...rights }, "")),
    field("Proof or terms (optional)", h("input", { name: "rights_note", placeholder: "Campaign link, email date, licence number" })),
    field("Credit (optional)", h("input", { name: "credit", placeholder: "@creator" })),
    h("div", {}, h("button", { class: "main" }, "Add footage")));
  openDialog("Add footage", form);
}

function make(source, pick, channels) {
  const input = (name, value) => h("input", { name, value, maxlength: 200 });
  const player = h("video", { src: `/media/sources/${source.id}#t=${pick.start},${pick.end}`, controls: true, preload: "metadata", style: "width:100%;max-height:260px;background:#000;border-radius:8px" });
  const number = (name, value) => h("input", { name, type: "number", step: "0.01", min: 0, value });
  const form = h("form", { class: "stack", onsubmit: act(async () => {
    const v = Object.fromEntries(new FormData(form));
    if (!v.channel) throw new Error("Create a clipping channel first.");
    await api(`/highlights/${pick.id}`, "PATCH", { title: v.title, header: v.header, commentary: v.commentary, start: +v.start, end: +v.end });
    const video = await api(`/highlights/${pick.id}/clip`, "POST", { channel_id: +v.channel });
    closeDialog();
    location.hash = `#/video/${video.id}`;
  }, "Rendering the clip") },
    player,
    h("div", { class: "grid" }, field("Start (seconds)", number("start", pick.start)), field("End (seconds)", number("end", pick.end))),
    field("Title", input("title", pick.title)),
    field("Your commentary, spoken before the clip", h("textarea", { name: "commentary", value: pick.commentary }), "At least a sentence or two of your own context. Captions and credit alone do not count as original on Instagram."),
    field("Text above the clip", h("input", { name: "header", maxlength: 120, value: pick.header.slice(0, 120) })),
    field("Channel", select("channel", Object.fromEntries(channels.map((c) => [c.id, c.name])), "")),
    h("div", {}, h("button", { class: "main" }, "Make clip")));
  openDialog("Make a clip", form);
}

export default {
  load: async () => {
    const [sources, channels, system] = await Promise.all([api("/sources"), api("/channels"), api("/system")]);
    return { sources, channels: channels.filter((c) => c.kind === "clips"), rights: system.rights };
  },
  render: ({ sources, channels, rights }) => h("div", {},
    h("div", { class: "head" }, h("h1", {}, "Footage"), plain("Add footage", () => add(rights), "main")),
    h("div", { class: "stack wide" }, sources.length ? sources.map((s) => h("section", { class: "stack" },
      h("div", { class: "row between" }, h("div", { class: "grow" }, h("h2", {}, s.title), h("div", { class: "small soft" }, [length(s.duration), rights[s.rights], s.credit].filter(Boolean).join(" · "))),
        h("div", { class: "row" }, tag(s.status), s.status === "failed" && btn("Try again", () => api(`/sources/${s.id}/analyse`, "POST"), "Trying again"),
          s.status === "ready" && btn("Find more moments", () => api(`/sources/${s.id}/analyse`, "POST"), "Looking again"))),
      s.error && h("div", { class: "note bad" }, s.error),
      s.highlights.length > 0 && h("div", { class: "list" }, s.highlights.map((p) => h("div", { class: "item" },
        h("div", { class: "num soft" }, String(p.score)),
        h("div", { class: "grow" }, h("div", { class: "title" }, p.title), h("div", { class: "small soft" }, `${length(p.start)} to ${length(p.end)} · ${Math.round(p.end - p.start)}s · ${p.reason}`)),
        h("div", { class: "row" }, p.status === "used" && tag("done", "Used"), plain(p.status === "used" ? "Make another" : "Make clip", () => make(s, p, channels), p.status === "used" ? "" : "main"),
          btn("Dismiss", () => api(`/highlights/${p.id}`, "PATCH", { status: "dismissed" }))))))))
      : h("div", { class: "list" }, empty("Add a podcast, stream or interview you have the right to use. It is transcribed on this computer and the strongest moments are listed here.")))),
};
