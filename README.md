# Faceless Studio

Run faceless YouTube channels and Instagram profiles from one dashboard on your own computer, from the first idea to the published post.

![The dashboard, showing videos to check, scheduled posts and recent posts](docs/dashboard.png)

## What it does

- **Finds ideas** from recent news and from the Instagram accounts you choose to watch.
- **Writes scripts** with Claude or Gemini, with alternative openings to pick from and a fact check.
- **Makes the video:** voice-over, stock footage or animated scenes, and captions. Vertical shorts or 8-minute horizontal videos.
- **Cuts clips** from longer footage you have the rights to, with your own commentary.
- **Waits for your approval** before anything goes out, unless you turn on automatic approval.
- **Schedules and posts** to YouTube and Instagram, and picks up where it left off if an upload is interrupted.
- **Works from your phone**, privately, through Tailscale.

New channels start in **sandbox mode**, which runs every step except the real upload.

## Quick start

You need [uv](https://docs.astral.sh/uv/), [ffmpeg](https://ffmpeg.org/) and, for animated scenes, [Node.js](https://nodejs.org/). It has only been run on macOS so far.

```bash
git clone https://github.com/qasimali000/faceless-studio.git
cd faceless-studio
uv sync
uv run studio up
```

Open <http://localhost:8787> and create a channel. No keys are needed to look around; without a writer connected, scripts are placeholders.

For animated scenes, also run:

```bash
npm install --prefix motion
```

## Connect your accounts

Copy `config/env.example` to `.env`, fill in what you want to use, and restart.

| For | Options |
|---|---|
| Scripts | Claude subscription (through Claude Code), Claude API, or Gemini API |
| Voice | Kokoro (free, runs locally), macOS voices, or ElevenLabs |
| Footage | Your own clips, Pixabay, or Pexels |
| Posting | YouTube Data API, Instagram through a Meta app |

[docs/SETUP.md](docs/SETUP.md) has the steps for each one.

## Keep it private

- The dashboard has no login and only listens on your own computer. Don't expose it to the internet.
- `.env` holds your keys and `data/` holds your videos and saved logins. Git ignores both. Back up `data/` yourself.

## How it is built

Python, FastAPI and SQLite, with ffmpeg for video, [Remotion](https://www.remotion.dev/) for animation and a plain JavaScript dashboard.

| Folder | Contents |
|---|---|
| `src/studio/` | The app: dashboard, job queue, video pipeline and publishing |
| `motion/` | Animated scenes, plus experimental samples |
| `tests/` | Tests |
| `docs/` | [Setup](docs/SETUP.md) and [design notes](docs/PLAN.md) |

The samples in `motion/samples/` use third-party tools that are not included here. The app works without them.

```bash
uv run pytest
uv run ruff check
```

## Your responsibility

Only use footage you have the rights to, check scripts before they go out, and follow the rules of YouTube and Instagram.

## Licence

[MIT](LICENSE). The code in `motion/samples/shotcraft/` comes from [Video Shotcraft](https://github.com/Vincentwei1021/video-shotcraft) under its own [Apache 2.0 licence](motion/samples/shotcraft/LICENSE). Remotion has [its own licence](https://www.remotion.dev/license), which larger companies must pay for.
