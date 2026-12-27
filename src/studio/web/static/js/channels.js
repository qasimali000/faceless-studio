import { act, api, btn, check, confirmThen, empty, field, h, platformName, select, tag, when } from "./core.js";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const zones = () => Object.fromEntries([...new Set([Intl.DateTimeFormat().resolvedOptions().timeZone, "UTC", ...Intl.supportedValuesOf("timeZone")])].map((z) => [z, z]));

function form(c, system) {
  const isNew = !c.id, st = { voice_provider: "kokoro", voice: "af_heart", format: "short", seconds: 60, long_seconds: 480, accent: "#FFD60A", colors: ["#17324D", "#C8553D"], fit: "blur", hashtags: [], ...c.style };
  const flag = (name, on) => h("input", { type: "checkbox", name, checked: on });
  const kind = select("kind", { narrated: "Narrated videos from ideas", clips: "Clips cut from footage" }, c.kind);
  const platform = select("platform", platformName, c.platform);
  kind.disabled = platform.disabled = !isNew;
  const provider = select("voice_provider", { kokoro: "Kokoro, natural (free)", elevenlabs: "ElevenLabs, most human (paid)", macos: "macOS, robotic (free)" }, st.voice_provider);
  const typed = h("input", { value: st.voice_provider === "kokoro" ? "" : st.voice, list: "voices", "aria-label": "Voice name or ID" });
  const picked = select("kokoro_voice", system.kokoro, st.voice);
  const sample = h("audio", { controls: true, preload: "none", style: "width:100%;margin-top:8px" });
  const voice = () => provider.value === "kokoro" ? picked.value : typed.value.trim();
  const syncVoice = () => {
    const own = provider.value === "kokoro";
    picked.hidden = sample.hidden = !own;
    typed.hidden = own;
    typed.placeholder = provider.value === "macos" ? "Daniel" : "ElevenLabs voice ID";
    if (own) sample.src = `/media/voices/${picked.value}`;
  };
  provider.addEventListener("change", () => { typed.value = ""; syncVoice(); });
  picked.addEventListener("change", syncVoice);
  syncVoice();
  const accounts = h("select", { name: "connection_id" });
  const narrated = [...Array(2)].map(() => h("div", { class: "stack" }));
  const el = h("form", { class: "panel stack wide" });
  const sync = () => {
    const mine = system.connections.filter((x) => x.platform === platform.value);
    accounts.replaceChildren(h("option", { value: "" }, "None"), ...mine.map((x) => h("option", { value: x.id, selected: x.id === c.connection_id }, x.label)));
    narrated.forEach((n) => (n.hidden = kind.value !== "narrated"));
    el.elements.fit.closest("label").hidden = kind.value !== "clips";
    for (const n of ["format", "long_minutes"]) el.elements[n].closest("label").hidden = platform.value !== "youtube";
    el.elements.privacy.closest("label").hidden = platform.value !== "youtube";
  };
  const save = async () => {
    const f = el.elements, on = (n) => f[n].checked, list = (v) => v.split(/[\s,#]+/).filter(Boolean), talk = kind.value === "narrated";
    const body = {
      name: f.name.value, platform: platform.value, kind: kind.value, niche: f.niche.value, audience: f.audience.value, tone: f.tone.value,
      style: { voice_provider: provider.value, voice: voice(), language: f.language.value, format: platform.value === "youtube" ? f.format.value : "short", seconds: +f.seconds.value, long_seconds: Math.round(f.long_minutes.value * 60), accent: f.accent.value, colors: [f.color1.value, f.color2.value], fit: f.fit.value, hashtags: list(f.hashtags.value), synthetic: !!st.synthetic, news: talk && on("news"), visuals: f.visuals.value, cta: f.cta.value, watch: list(f.watch.value.replaceAll("@", "")) },
      slot_days: [...el.querySelectorAll("[name=day]:checked")].map((x) => +x.value), slot_times: list(f.times.value), timezone: f.timezone.value,
      mode: f.mode.value, privacy: f.privacy.value, connection_id: accounts.value ? +accounts.value : null,
      autopilot: talk && on("autopilot"), auto_approve: on("auto_approve"), review_scripts: talk ? on("review_scripts") : true,
    };
    await api(isNew ? "/channels" : `/channels/${c.id}`, isNew ? "POST" : "PUT", body);
    el.removeAttribute("data-dirty");
    location.hash = "#/channels";
  };
  el.addEventListener("submit", act(save, "Saved"));
  narrated[0].append(
    h("div", { class: "grid" }, field("Audience", h("input", { name: "audience", value: c.audience || "" })), field("Tone", h("input", { name: "tone", value: c.tone || "", placeholder: "Dry, curious, no hype" })),
      field("Script language", h("input", { name: "language", value: st.language || "", placeholder: "English" })), field("Short length (seconds)", h("input", { name: "seconds", type: "number", min: 10, max: 180, value: Math.min(st.seconds, 180) })),
      field("Long video length (minutes)", h("input", { name: "long_minutes", type: "number", min: 3, max: 30, step: 0.5, value: st.long_seconds / 60 }), "YouTube places mid-video ads from 8 minutes."),
      field("Autopilot makes", select("format", { short: "Shorts", long: "Long videos" }, st.format)),
      field("Instagram accounts to watch", h("input", { name: "watch", value: (st.watch || []).join(", "), placeholder: "username, username" }), "Public business or creator accounts. Their standout recent posts inform new ideas. Needs a connected Instagram account.")),
    h("div", { class: "row" }, "Background colours when no footage is found", h("input", { type: "color", name: "color1", value: st.colors[0], "aria-label": "First colour" }), h("input", { type: "color", name: "color2", value: st.colors[1] || st.colors[0], "aria-label": "Second colour" })));
  narrated[0].append(h("div", { class: "grid" },
    field("Visuals", select("visuals", { stock: "Stock footage and your own clips", animated: "Animated graphics", proof: "Proof: highlighted source pages" }, st.visuals || "stock"), "Animation and proof apply to vertical videos. Long videos use footage. Proof needs videos with web sources."),
    field("Ending", select("cta", { comment: "Ask viewers to comment a word", follow: "Ask to follow, save or share", none: "No call to action" }, st.cta || (c.platform === "instagram" ? "comment" : "none")), "With comments, the studio writes the reply but you send it.")));
  narrated[1].append(
    check("News channel", flag("news", !!st.news), "Searches the web for the past week's news before suggesting ideas and writing scripts. Needs your Claude plan, and uses more of it."),
    check("Autopilot", flag("autopilot", c.autopilot), "Turns queued ideas into videos to fill the next three days of slots, and asks for new ideas when it runs out."),
    check("Let me read scripts before production", flag("review_scripts", c.review_scripts ?? true)));
  el.append(
    h("fieldset", { style: "border:0;padding:0" }, h("div", { class: "grid" }, field("Name", h("input", { name: "name", required: true, maxlength: 120, value: c.name || "" })), field("Platform", platform), field("Type", kind)),
      field("Niche", h("textarea", { name: "niche", value: c.niche || "", placeholder: "Overlooked engineering failures and what they changed" }), "Be specific. This steers every idea and script."), narrated[0]),
    h("fieldset", {}, h("legend", {}, "Voice and look"),
      h("div", { class: "grid" }, field("Voice provider", provider), h("div", { class: "field" }, h("span", {}, "Voice"), picked, typed, sample),
        field("Framing", select("fit", { blur: "Whole picture on a blurred background", crop: "Fill the screen" }, st.fit)), field("Hashtags on every post", h("input", { name: "hashtags", value: st.hashtags.join(" ") }))),
      h("datalist", { id: "voices" }, system.voices.map((v) => h("option", { value: v }))),
      h("div", { class: "row" }, "Caption highlight", h("input", { type: "color", name: "accent", value: st.accent, "aria-label": "Caption highlight colour" })),
      !isNew && h("p", { class: "hint" }, "Your own footage goes in ", h("code", {}, c.library), " and music in its ", h("code", {}, "music"), " folder.")),
    h("fieldset", {}, h("legend", {}, "Posting times"),
      h("div", { class: "days" }, DAYS.map((d, i) => h("label", {}, h("input", { type: "checkbox", name: "day", value: i, checked: (c.slot_days || [0, 1, 2, 3, 4, 5, 6]).includes(i) }), d))),
      h("div", { class: "grid" }, field("Times", h("input", { name: "times", value: (c.slot_times || ["18:00"]).join(", "), placeholder: "09:00, 18:00" })), field("Timezone", select("timezone", zones(), c.timezone || Intl.DateTimeFormat().resolvedOptions().timeZone)))),
    h("fieldset", {}, h("legend", {}, "Automation"), narrated[1],
      check("Approve automatically when every check passes", flag("auto_approve", c.auto_approve), "Skips your final look. YouTube and Instagram both penalise channels that post repetitive or unoriginal videos, so keep this off until you trust the output.")),
    h("fieldset", {}, h("legend", {}, "Account"),
      h("div", { class: "grid" }, field("Connected account", accounts), field("Mode", select("mode", { sandbox: "Sandbox: never uploads", live: "Live: really posts" }, c.mode || "sandbox")), field("Visibility", select("privacy", { public: "Public", unlisted: "Unlisted", private: "Private" }, c.privacy || "public"))),
      h("p", { class: "hint" }, "Connect accounts under ", h("a", { href: "#/accounts" }, "Accounts & system"), ".")),
    h("div", { class: "row between" }, h("div", { class: "row" }, h("button", { class: "main" }, isNew ? "Create channel" : "Save"), h("a", { class: "button", href: "#/channels" }, "Cancel")),
      !isNew && h("button", { type: "button", class: "danger", onclick: confirmThen(`Archive ${c.name}? Its scheduled posts will be cancelled.`, "Archive", async () => { await api(`/channels/${c.id}/archive`, "POST"); location.hash = "#/channels"; }, "Archived") }, "Archive")));
  kind.addEventListener("change", sync);
  platform.addEventListener("change", sync);
  sync();
  return el;
}

export default {
  load: async (id) => {
    const channels = await api("/channels");
    if (!id) return { channels };
    const { connections, voices, kokoro } = await api("/system");
    return { channel: id === "new" ? {} : channels.find((c) => c.id === +id), system: { connections, voices, kokoro } };
  },
  render: ({ channels, channel, system }, id) => {
    if (id) return channel ? h("div", {}, h("div", { class: "head" }, h("h1", {}, channel.id ? channel.name : "New channel")), form(channel, system)) : h("div", { class: "note bad" }, "That channel no longer exists.");
    return h("div", {}, h("div", { class: "head" }, h("h1", {}, "Channels"), h("a", { class: "button main", href: "#/channels/new" }, "New channel")),
      h("div", { class: "list" }, channels.length ? channels.map((c) => h("a", { class: "item", href: `#/channels/${c.id}` },
        h("div", { class: "grow" }, h("div", { class: "title" }, c.name), h("div", { class: "small soft" }, [platformName[c.platform], c.kind === "clips" ? "Clips" : "Narrated", c.connection || "no account", c.next_slot ? `next free slot ${when(c.next_slot)}` : "no posting times"].join(" · "))),
        h("div", { class: "row" }, c.posted > 0 && h("span", { class: "small soft num" }, `${c.posted} posted, ${c.views.toLocaleString()} views`), c.autopilot && tag("", "Autopilot"),
          c.connection_ok === false && tag("expired"), c.mode === "live" ? tag("good", "Live") : tag("", "Sandbox")))) : empty("No channels yet.")));
  },
};
