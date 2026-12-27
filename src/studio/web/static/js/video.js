import { act, api, btn, check, closeDialog, confirmThen, empty, field, h, length, localInput, named, openDialog, plain, select, tag, toast, when } from "./core.js";

const BUSY = ["scripting", "producing"];

function sceneRow(scene, i, remove) {
  return h("div", { class: "scene" }, h("span", { class: "soft num" }, String(i + 1)),
    h("div", { class: "stack tight" },
      h("textarea", { "data-k": "narration", "aria-label": `Scene ${i + 1} narration`, value: scene.narration }),
      h("div", { class: "grid" },
        h("input", { "data-k": "visual_query", "aria-label": `Scene ${i + 1} footage search`, placeholder: "Footage to search for", value: scene.visual_query || "" }),
        h("input", { "data-k": "on_screen", "aria-label": `Scene ${i + 1} on-screen text`, placeholder: "On-screen text (optional)", maxlength: 80, value: scene.on_screen || "" }))),
    plain("Remove", remove));
}

function editor(v, youtube) {
  const clip = v.kind === "clip", locked = BUSY.includes(v.status) || v.posts.some((p) => ["publishing", "published"].includes(p.status));
  let scenes = (v.script.scenes || []).map((s) => ({ ...s }));
  const box = h("div", { class: "stack" });
  const read = () => [...box.querySelectorAll(".scene")].map((row) => Object.fromEntries([...row.querySelectorAll("[data-k]")].map((el) => [el.dataset.k, el.value])));
  const draw = () => box.replaceChildren(...scenes.map((s, i) => sceneRow(s, i, () => { scenes = read(); scenes.splice(i, 1); draw(); form.setAttribute("data-dirty", ""); })));
  const get = (name) => form.elements[name].value;
  const finish = async (body) => {
    const result = await api(`/videos/${v.id}`, "PATCH", body);
    form.removeAttribute("data-dirty");
    return result;
  };
  const save = async () => {
    const body = { title: get("title"), description: get("description"), hashtags: get("hashtags").split(/[\s,#]+/).filter(Boolean), synthetic: form.elements.synthetic.checked };
    if (clip) Object.assign(body, { commentary: get("commentary"), header: get("header") });
    else if (youtube) body.format = get("format");
    if (v.script.keyword) body.reply = get("reply");
    if (clip) return finish(body);
    if (scenes.length || box.children.length) body.scenes = read().filter((s) => s.narration.trim());
    return finish(body);
  };
  const render = async () => { await save(); await api(`/videos/${v.id}/produce`, "POST"); };
  const form = h("form", { class: "panel stack", onsubmit: act(save, "Saved") },
    h("fieldset", { disabled: locked, style: "border:0;padding:0" },
      field("Title", h("input", { name: "title", required: true, maxlength: 200, value: v.title })),
      !clip && youtube && field("Format", select("format", { short: "Short: vertical", long: "Long: widescreen" }, v.format), "Changing this needs a new render. To change the length too, use Rewrite with a note."),
      clip ? [
        field("Your commentary, spoken before the clip", h("textarea", { name: "commentary", value: v.script.commentary || "" }), "Add context or a point of view the clip does not have. This is what makes a clip count as original."),
        field("Text above the clip", h("input", { name: "header", maxlength: 120, value: v.script.header || "" })),
      ] : [h("h3", {}, "Script"), v.status === "script_review" && v.script.hooks?.length > 0 && h("div", { class: "stack tight" },
        h("p", { class: "small soft" }, "Scene 1 is the opening. You can swap it for one of these:"),
        v.script.hooks.map((x, i) => h("div", { class: "note row between" }, h("div", { class: "grow" }, h("b", {}, x.line), x.on_screen && h("div", { class: "small soft" }, `On screen: ${x.on_screen}`)),
          btn("Use this opening", async () => { if (form.hasAttribute("data-dirty")) await save(); await api(`/review/${v.id}/hook`, "POST", { number: i + 1 }); }, "Opening changed")))), box, h("div", {}, plain("Add scene", () => { scenes = [...read(), { narration: "" }]; draw(); }))],
      field("Description", h("textarea", { name: "description", value: v.description })),
      v.script.keyword && field(`Reply to send when someone comments ${v.script.keyword}`, h("textarea", { name: "reply", rows: 6, maxlength: 1000, value: v.script.reply || "" }), "The studio does not send this for you. Check it says what the video promises."),
      v.script.keyword && h("div", {}, plain("Copy reply", () => navigator.clipboard.writeText(form.elements.reply.value).then(() => toast("Copied")))),
      field("Hashtags", h("input", { name: "hashtags", value: v.hashtags.join(" ") })),
      check("Contains realistic AI-generated people, places or events", h("input", { type: "checkbox", name: "synthetic", checked: v.synthetic }), "Adds the platform's AI label when posted."),
      h("div", { class: "row" },
        ["script_review"].includes(v.status) ? btn("Save and produce", render, "Production started", "main") : btn("Save and re-render", render, "Rendering again"),
        h("button", {}, "Save text only"),
        !clip && ["script_review", "review", "rejected", "failed"].includes(v.status) && plain("Rewrite with a note", () => rewrite(v)))));
  draw();
  return form;
}

function rewrite(v) {
  const note = h("textarea", { placeholder: "e.g. Too slow at the start. Lead with the crash." });
  openDialog("Rewrite the script", field("What should change?", note), h("div", {}, btn("Rewrite", async () => {
    await api(`/videos/${v.id}/rewrite`, "POST", { feedback: note.value });
    document.querySelector("#main form")?.removeAttribute("data-dirty");
    closeDialog();
  }, "Rewriting", "main")));
}

function schedule(v, channels) {
  const boxes = channels.filter((c) => !v.posts.some((p) => p.channel_id === c.id && ["scheduled", "publishing", "published"].includes(p.status)));
  const at = h("input", { type: "datetime-local", min: localInput(Date.now() / 1000) });
  const form = h("form", { class: "stack", onsubmit: act(async () => {
    const ids = [...form.querySelectorAll(":checked")].map((x) => +x.value);
    if (!ids.length) throw new Error("Choose at least one channel.");
    await api(`/videos/${v.id}/posts/schedule`, "POST", { channel_ids: ids, at: at.value ? new Date(at.value) / 1000 : null });
    closeDialog();
  }, "Scheduled") },
    boxes.length ? boxes.map((c) => check(`${c.name} ${c.mode === "sandbox" ? "(sandbox)" : ""}`, h("input", { type: "checkbox", value: c.id, checked: c.id === v.channel_id }), c.next_slot ? `Next free slot: ${when(c.next_slot)}` : "No posting slots set")) : h("p", {}, "It is already on every channel."),
    field("Time (optional)", at, "Leave empty to use each channel's next free slot."),
    boxes.length > 0 && h("div", {}, h("button", { class: "main" }, "Schedule")));
  openDialog("Schedule this video", form);
}

const postRow = (p, channels) => h("div", { class: "item" },
  h("div", { class: "grow" }, h("div", { class: "title" }, named(channels, p.channel_id)),
    h("div", { class: "small soft" }, [when(p.published_at || p.scheduled_at), p.error || p.note, p.metrics.views !== undefined && `${p.metrics.views} views`].filter(Boolean).join(" · "))),
  h("div", { class: "row" }, tag(p.status),
    p.url && p.mode === "live" && h("a", { href: p.url, target: "_blank", rel: "noopener" }, "Open"),
    ["scheduled", "failed", "missed"].includes(p.status) && [
      btn("Post now", () => api(`/posts/${p.id}/now`, "POST"), "Posting"),
      p.status !== "scheduled" && btn("Next free slot", () => api(`/posts/${p.id}/reschedule`, "POST", {}), "Rescheduled"),
      btn("Cancel", () => api(`/posts/${p.id}/cancel`, "POST"), "Cancelled")]));

const link = (url, text) => url ? h("a", { href: url, target: "_blank", rel: "noopener" }, text) : text;
const stockSites = { pixabay: "Pixabay", pexels: "Pexels" };
const credit = (f) => h("div", {}, `Scene ${f.scene}: `,
  stockSites[f.source] ? [link(f.url, `${stockSites[f.source]} clip ${f.id}`), " by ", link(f.creator_url, f.creator), `, downloaded ${new Date(f.downloaded_at * 1000).toLocaleDateString()}`]
    : f.source === "animation" ? "animation drawn by the studio"
    : f.source === "library" ? `your file ${f.file}` : `plain background. ${f.reason}`);

const places = { title: "Title", description: "Description", reply: "Reply", hook: "Other opening" };
const verdicts = { confirmed: ["good", "Confirmed"], unconfirmed: ["warn", "Not confirmed"], wrong: ["bad", "Probably wrong"] };
function factList(v) {
  const f = v.script.facts;
  if (!f || (!f.claims?.length && !f.fixed?.length)) return null;
  return h("details", {}, h("summary", { class: "soft" }, `Fact check: ${(f.claims || []).filter((c) => c.verdict === "confirmed").length} of ${(f.claims || []).length} confirmed${f.fixed?.length ? `, ${f.fixed.length} corrected` : ""}${v.facts_current ? "" : " (before your last edit)"}`),
    h("div", { class: "small stack", style: "margin-top:10px" },
      (f.fixed || []).map((x) => h("div", { class: "note" }, h("b", {}, `${x.place} was corrected`), h("div", { class: "soft" }, `Before: ${x.before}`), h("div", {}, `Now: ${x.after}`))),
      (f.claims || []).map((c) => h("div", {}, h("span", { class: `tag ${verdicts[c.verdict][0]}` }, verdicts[c.verdict][1]), ` ${places[c.place] || `Scene ${c.scene}`}: ${c.claim} `, c.verdict !== "confirmed" && `${c.note} `, c.url && link(c.url, "Source")))));
}

export default {
  load: async (id) => { const [v, channels] = await Promise.all([api(`/videos/${id}`), api("/channels")]); return { v, channels }; },
  render: ({ v, channels }) => {
    const go = (action) => () => api(`/videos/${v.id}/${action}`, "POST");
    const sources = v.script.sources || [], credits = v.script.footage || [];
    return h("div", {},
      h("div", { class: "head" }, h("div", { class: "stack tight grow" }, h("h1", {}, v.title), h("div", { class: "row soft" }, tag(v.status), [named(channels, v.channel_id), v.duration > 0 && length(v.duration), v.stage].filter(Boolean).join(" · "))),
        h("div", { class: "row" },
          v.has_file && h("a", { class: "button", href: `/media/videos/${v.id}?download=1`, download: "" }, "Download"),
          v.status === "review" && btn("Approve", go("approve"), "Approved", "main"),
          v.status === "approved" && plain("Schedule", () => schedule(v, channels), "main"),
          ["script_review", "review", "approved"].includes(v.status) && (v.checking ? h("button", { disabled: true }, "Checking...") : btn("Check again", () => api(`/review/${v.id}/check`, "POST"), "Checking facts and pictures")),
          v.status === "failed" && btn("Try again", go("retry"), "Trying again", "main"),
          ["script_review", "review", "failed"].includes(v.status) && h("button", { type: "button", class: "danger", onclick: confirmThen("Reject this video?", "Reject", go("reject"), "Rejected") }, "Reject"))),
      h("div", { class: `watch ${v.format === "long" ? "wide" : ""}` },
        h("div", { class: "sticky" }, v.has_file ? h("div", { class: "stack" }, h("video", { src: `/media/videos/${v.id}?v=${v.stamp}`, poster: `/media/thumbs/${v.id}?v=${v.stamp}`, controls: true, playsinline: true, preload: "metadata" }),
            ["review", "approved"].includes(v.status) && !v.posts.some((p) => ["publishing", "published"].includes(p.status)) && h("div", {},
              btn("Use this moment as the cover", () => api(`/review/${v.id}/cover`, "POST", { at: document.querySelector("#main video").currentTime }), "Cover changed"),
              h("p", { class: "small soft" }, v.script.cover_by_hand ? "You chose this cover." : v.script.look?.why ? `Cover picked by the studio: ${v.script.look.why}` : "Pause where you want it first.")))
          : h("div", { class: "blankvideo" }, BUSY.includes(v.status) ? v.stage || "Working on it" : "Not rendered yet")),
        h("div", { class: "stack wide" },
          (v.error || v.checks.length > 0) && h("div", { class: "stack tight" }, v.error && h("div", { class: "note bad" }, v.error),
            v.checks.map((c) => h("div", { class: `note ${c.level === "block" ? "bad" : "warn"}` }, c.level === "block" ? "Cannot go live: " : "", c.message))),
          v.status === "approved" && h("section", { class: "stack" }, h("h2", {}, "Posts"), h("div", { class: "list" }, v.posts.length ? v.posts.map((p) => postRow(p, channels)) : empty("Approved but not scheduled."))),
          !v.can_find_footage && !(v.format === "short" && channels.find((c) => c.id === v.channel_id)?.style.visuals !== "stock") && !BUSY.includes(v.status) && h("div", { class: "note warn" }, "This will render without footage, on a plain moving background. Add a Pixabay key, or your own clips to the channel's folder. ", h("a", { href: "#/accounts" }, "See setup")),
          editor(v, channels.find((c) => c.id === v.channel_id)?.platform === "youtube"),
          v.source && h("p", { class: "small soft" }, `Footage: ${v.source.title}. Rights: ${v.source.rights}${v.source.rights_note ? `, ${v.source.rights_note}` : ""}.`),
          factList(v),
          sources.length > 0 && h("div", { class: "small" }, h("h3", {}, "Sources used for the script"), h("p", { class: "soft" }, "Check key claims against these before you approve."), sources.map((s) => h("div", {}, h("a", { href: s.url, target: "_blank", rel: "noopener" }, s.title), s.date && ` (${s.date})`))),
          credits.length > 0 && h("details", {}, h("summary", { class: "soft" }, "Footage used"),
            h("div", { class: "small", style: "margin-top:10px" }, h("p", { class: "soft" }, "Keep this. If a clip gets a copyright claim, it shows where the clip came from."), credits.map(credit))),
          h("details", {}, h("summary", { class: "soft" }, "History"), h("div", { class: "log", style: "margin-top:10px" }, v.events.map((e) => h("div", {}, h("span", { class: "soft" }, when(e.at)), h("span", { class: e.level }, e.message))))))));
  },
};
