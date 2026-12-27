import { act, api, closeDialog, empty, h, length, named, openDialog, btn, plain, toast, when } from "./core.js";

const facts = (v) => {
  if (v.facts === null || v.checks.some((c) => c.code === "facts_unchecked")) return null;
  const doubtful = v.checks.filter((c) => ["fact_wrong", "fact_unconfirmed"].includes(c.code)).length;
  return v.facts > 0 && h("span", { class: `tag ${doubtful ? "warn" : "good"}` }, doubtful ? `${v.facts - doubtful} of ${v.facts} facts confirmed` : `All ${v.facts} facts confirmed`);
};

function card(v, slot) {
  const where = !slot ? "No free posting slot" : v.live ? `Goes out for real ${when(slot)}` : `Practice run ${when(slot)}`;
  return h("article", { class: "pick" },
    h("video", { class: v.format === "long" ? "wide" : "", src: `/media/videos/${v.id}?v=${v.stamp}`, poster: `/media/thumbs/${v.id}?v=${v.stamp}`, controls: true, playsinline: true, preload: "none" }),
    h("div", { class: "stack tight" },
      h("a", { class: "clip-title", href: `#/video/${v.id}` }, v.title),
      h("div", { class: "small soft" }, `${v.channel}, ${length(v.duration)}. ${where}`),
      h("div", { class: "row" }, facts(v)),
      v.checks.map((c) => h("div", { class: `note small ${c.level === "block" ? "bad" : "warn"}` }, c.message)),
      h("details", { class: "small" }, h("summary", { class: "soft" }, "Script and caption"), h("p", {}, v.words.join(" ")), h("p", { class: "soft", style: "margin-top:8px" }, `${v.description} ${v.hashtags.map((t) => "#" + t).join(" ")}`))),
    h("label", { class: "check choose" }, h("input", { type: "checkbox", name: "pick", value: v.id }), h("span", {}, "Approve this one")));
}

export default {
  load: async () => { const [r, channels] = await Promise.all([api("/review"), api("/channels")]); return { r, channels }; },
  render: ({ r, channels }) => {
    const next = Object.fromEntries(Object.entries(r.slots).map(([id, times]) => [id, [...times]]));
    const count = h("span", { class: "soft" }), go = h("button", { class: "main", disabled: true }, "Approve and schedule");
    const picked = () => [...form.querySelectorAll("[name=pick]:checked")].map((x) => +x.value);
    const update = () => { const n = picked().length; go.disabled = !n; count.textContent = n ? `${n} chosen` : "Watch, then tick the ones you want"; };
    const send = async () => {
      const results = await api("/review/approve", "POST", { video_ids: picked() });
      form.removeAttribute("data-dirty");
      closeDialog();
      for (const x of results.filter((y) => y.error)) toast(`${x.title}: ${x.error}`, "bad");
      const good = results.filter((x) => !x.error).length;
      if (good) toast(`${good} scheduled. See the calendar.`);
    };
    const form = h("form", { class: "stack wide", onchange: update, onsubmit: act(async () => {
      const real = r.videos.filter((v) => picked().includes(v.id) && v.live);
      if (!real.length) return send();
      openDialog(`${real.length} ${real.length === 1 ? "video goes" : "videos go"} out for real`,
        h("p", {}, "At their posting times these are uploaded to the connected account:"),
        h("ul", { class: "small" }, real.map((v) => h("li", {}, `${v.title}: ${v.channel}, ${v.public ? "public" : "not public"}`))),
        h("div", { class: "row" }, btn("Approve and schedule", send, "", "main"), plain("Go back", closeDialog)));
      return false;
    }) },
      h("div", { class: "picks" }, r.videos.map((v) => card(v, next[v.channel_id]?.shift()))),
      r.videos.length > 0 && h("div", { class: "bar" }, go,
        plain("Tick all", () => { form.querySelectorAll("[name=pick]").forEach((x) => (x.checked = true)); form.setAttribute("data-dirty", ""); update(); }), count));
    update();
    return h("div", { class: "stack wide" },
      h("div", {}, h("h1", {}, r.videos.length ? `${r.videos.length} ${r.videos.length === 1 ? "video" : "videos"} to approve` : "No videos to approve"),
        r.videos.length > 0 && h("p", { class: "soft" }, "Each one you approve takes its channel's next free posting time, in this order.")),
      r.videos.length ? form : empty("Finished videos show up here, so you can approve a whole week in one go."),
      r.scripts.length > 0 && h("section", { class: "stack" }, h("h2", {}, "Scripts to check first"),
        h("div", { class: "list" }, r.scripts.map((v) => h("a", { class: "item", href: `#/video/${v.id}` }, h("div", { class: "grow" }, h("div", { class: "title" }, v.title), h("div", { class: "small soft" }, named(channels, v.channel_id))))))));
  },
};
