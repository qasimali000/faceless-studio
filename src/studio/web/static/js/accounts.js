import { alertsPanel } from "./alerts.js";
import { api, confirmThen, empty, h, platformName, tag, when } from "./core.js";

const setup = {
  plan: ["Claude plan, writes ideas and scripts on your subscription", "Install Claude Code and sign in with your Claude account"],
  claude: ["Claude API, pay per use", "Run ant auth login in a terminal, or put ANTHROPIC_API_KEY in .env"],
  gemini: ["Gemini, used instead of Claude if set up", "Put GEMINI_API_KEY in .env. Google gives out free keys at aistudio.google.com"],
  elevenlabs: ["ElevenLabs, natural voices", "Put ELEVENLABS_API_KEY in .env"],
  pixabay: ["Pixabay, free stock footage", "Put PIXABAY_API_KEY in .env"],
  pexels: ["Pexels, more stock footage (optional)", "Pexels has paused new keys. If you have one, put PEXELS_API_KEY in .env"],
  youtube: ["YouTube app keys", "Put YOUTUBE_CLIENT_ID and YOUTUBE_CLIENT_SECRET in .env"],
  instagram: ["Instagram app keys", "Put META_APP_ID and META_APP_SECRET in .env"],
};

export default {
  load: async () => { const [s, alerts] = await Promise.all([api("/system"), api("/alerts")]); return { s, alerts }; },
  render: ({ s, alerts }) => {
    const result = new URLSearchParams(location.hash.split("?")[1]).get("result");
    const connect = (p) => s.providers[p] ? h("a", { class: "button", href: `/oauth/${p}/start` }, `Connect ${platformName[p]}`) : h("button", { disabled: true, title: "Add the app keys first" }, `Connect ${platformName[p]}`);
    return h("div", {}, h("div", { class: "head" }, h("h1", {}, "Accounts & system"), h("div", { class: "row" }, connect("youtube"), connect("instagram"))),
      h("div", { class: "stack wide" },
        result && h("div", { class: `note ${result === "connected" ? "good" : "warn"}` }, result === "connected" ? "Account connected. Now choose it on the channel and switch the channel to Live." : "Sign-in was cancelled."),
        s.workers_stalled && h("div", { class: "note bad" }, "Work is queued but nothing is processing it. Start everything with: uv run studio up"),
        h("section", { class: "stack" }, h("h2", {}, "Connected accounts"), h("div", { class: "list" }, s.connections.length ? s.connections.map((c) => h("div", { class: "item" },
          h("div", { class: "grow" }, h("div", { class: "title" }, c.label), h("div", { class: "small soft" }, platformName[c.platform])),
          h("div", { class: "row" }, tag(c.status), h("button", { type: "button", onclick: confirmThen(`Disconnect ${c.label}? Its channels go back to sandbox.`, "Disconnect", () => api(`/connections/${c.id}/remove`, "POST"), "Disconnected") }, "Disconnect")))) : empty("No accounts connected. Channels run in sandbox until you connect one."))),
        alertsPanel(alerts),
        h("section", { class: "stack" }, h("div", {}, h("h2", {}, "Services"), h("p", { class: "small soft" }, `Scripts are written by ${{ "claude-plan": "Claude, on your own plan", claude: "the Claude API", gemini: "Gemini", demo: "nobody yet, so they are placeholders" }[s.writer]}. Restart the studio after changing .env. Full steps are in docs/SETUP.md.`)),
          h("div", { class: "list" }, Object.entries(setup).map(([key, [name, how]]) => h("div", { class: "item" }, h("div", { class: "grow" }, h("div", { class: "title" }, name), !s.providers[key] && h("div", { class: "small soft" }, how)), s.providers[key] ? tag("good", "Set up") : tag("", "Not set up"))))),
        h("div", { class: "two" },
          h("section", { class: "stack" }, h("h2", {}, "Activity"), h("div", { class: "panel log" }, s.events.length ? s.events.map((e) => h("div", {}, h("span", { class: "soft" }, when(e.at)), h("span", { class: e.level }, e.message))) : h("p", { class: "soft" }, "Nothing has happened yet."))),
          h("section", { class: "stack" }, h("h2", {}, "Background work"), h("div", { class: "list" }, s.jobs.length ? s.jobs.slice(0, 20).map((j) => h("div", { class: "item" },
            h("div", { class: "grow" }, h("div", {}, j.kind), h("div", { class: "small soft" }, [when(j.finished_at || j.created_at), j.attempts > 1 && `attempt ${j.attempts}`, j.status !== "done" && j.error].filter(Boolean).join(" · "))), tag(j.status))) : empty("No jobs yet."))))));
  },
};
