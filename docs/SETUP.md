# Setup

```bash
uv sync
```
```bash
uv run studio up
```

Open http://localhost:8787. Everything runs in sandbox mode with no keys. Copy
`config/env.example` to `.env` to add keys, then restart.

## Script writing (Claude or Gemini)
The easiest way is your own Claude subscription: install Claude Code and sign in with your Claude account.
This shares your plan's normal limits and is for your own use only, not for running the studio for others.

For pay-per-use, run `ant auth login`, or set `ANTHROPIC_API_KEY`.

Or use Gemini: create a free key at https://aistudio.google.com/apikey and set `GEMINI_API_KEY`. It is used
instead of Claude when set; `STUDIO_LLM=claude-plan` switches back. On the free allowance Google may use what you
send to improve its products. A Google AI Plus plan does not include API use. Without any of these, the studio writes labelled
placeholder scripts that cannot be posted live.

## Voice
Kokoro is the default for new channels: natural, free, and runs on this computer. Its model (350 MB)
downloads on first use. It speaks English here. macOS voices also work but sound robotic. Set `ELEVENLABS_API_KEY` for better voices and exact caption timing.

## Visuals
Put your own clips in `data/library/<channel id>/`, or set `PIXABAY_API_KEY` for stock footage
(log in at pixabay.com, then copy the key shown on https://pixabay.com/api/docs/). `PEXELS_API_KEY` also works,
but Pexels has paused new keys. With both, Pixabay is searched first.
Otherwise animated gradients are used, and the video page warns you.
Each video keeps a list of the clips it used, with links and creators, under *Footage used*.

## YouTube
1. In Google Cloud Console, create a project and enable **YouTube Data API v3**.
2. Configure the OAuth consent screen. While its status is **Testing**, Google expires logins after 7 days,
   so move it to **In production** for unattended posting.
3. Create an OAuth client of type *Web application* with redirect URI
   `http://localhost:8787/oauth/youtube/callback`.
4. Set `YOUTUBE_CLIENT_ID` and `YOUTUBE_CLIENT_SECRET`, restart, then use *Connect YouTube* once per channel.
5. If the studio reports that YouTube kept an upload private, your project needs Google's API compliance audit.

## Instagram
1. Each profile must be a **professional** account linked to a Facebook Page you manage.
2. In Meta for Developers, create an app with *Facebook Login for Business* and *Instagram > API setup with
   Facebook login*. Leave it in Development mode.
3. Add redirect URI `http://localhost:8787/oauth/instagram/callback`.
4. Set `META_APP_ID` and `META_APP_SECRET`, restart, then *Connect Instagram*. All linked profiles are added.
5. Accounts you do not own or manage need Meta App Review (Advanced Access).

## Going live
On the channel, choose the connection and switch **Sandbox** to **Live**.

## Backups
Back up `data/`. `data/secret.key` decrypts the saved logins; without it you must reconnect accounts.

## Phone access
Install Tailscale on the computer and the phone with the same account. Put the computer's Tailscale name and your
account in `data/phone.json` (`{"host": "name.tailnet.ts.net", "login": "you@example.com"}`), restart, then run
`tailscale serve --bg 8787`. Only that account can get in. Never use `tailscale funnel`: it is public, and the
studio has no login. Connecting YouTube or Instagram still has to be done on the computer.

## Phone alerts
Open the studio on the phone through its Tailscale address, then *Accounts & system > Phone alerts*. On iPhone, first
use Share > Add to Home Screen in Safari and open it from the new icon. Messages are encrypted for your phone, so Apple
or Google pass them on without being able to read them. `data/push.key` identifies the studio; if it is lost, turn
alerts on again.
