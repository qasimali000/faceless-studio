# Faceless Studio: plan and architecture

One local control room for many faceless YouTube channels and Instagram clipping
profiles: idea -> script -> voice -> visuals -> render -> review -> schedule -> post -> learn.

## The two production lines

**Narrated** (faceless channels)
`idea -> script -> [script review] -> voice + visuals + render -> review -> schedule -> post`

**Clips** (clipping profiles)
`footage + rights -> transcript -> highlights -> your commentary -> render -> review -> schedule -> post`

Both end in the same renderer, review gate, calendar and publisher.

## What the platforms dictate

| Fact (checked against primary docs, Dec 2026) | Design consequence |
|---|---|
| YouTube uploads have their own quota: 100 per day **per API project** | Rolling 24h cap per platform, shared by all YouTube channels |
| Instagram allows 100 API posts per account per 24h in one place and 50 in another | Default cap 50 per account |
| Direct file upload to Instagram needs *Facebook* Login; Instagram Login needs a public video URL | We use Facebook Login: no public hosting, and one login connects many profiles |
| Instagram stops recommending accounts that mostly repost. A border, watermark, subtitles or a credit do **not** count as original | Rights are required per source; clips without commentary are flagged and never auto-approved |
| YouTube demonetises templated, repetitive channels, channel-wide | Script similarity check per channel; human review on by default |
| Google docs disagree on whether unaudited projects are forced to private | The privacy YouTube actually applied is read back after upload and flagged |

## Architecture

```
browser --> web (FastAPI) --+
                            +--> SQLite (WAL): state, job queue, event log
worker: cpu lane (renders) -+
worker: io lane (LLM, posting, metrics, scheduler tick)
```

- `domain/`     models, state machine, slots, preflight. No I/O.
- `infra/`      database, queue, encryption, settings
- `providers/`  swappable: script (Claude), voice, visuals, transcription
- `pipeline/`   ffmpeg renderer and job handlers
- `publishing/` YouTube, Instagram, sandbox
- `web/`        JSON API and dashboard

### Reliability rules

1. Every step is a database job with a lease and heartbeat. A crashed worker's job is picked up again.
2. Failures are classed: retry with backoff, wait (platform still processing, cap reached), or stop and tell a human.
3. Posting is resumable. The upload session or container id is saved before use, and a retry asks the
   platform what happened first. If that is unknowable, it stops rather than risk a double post.
4. One post per video per channel, enforced by the database.
5. If the machine was off past the grace period, a post becomes `missed` instead of firing at a random hour.
6. New channels start in **sandbox** mode, which runs everything except the real upload.
7. Three failures in 24h pause a channel's autopilot.

### Scaling path

- More renders: raise `STUDIO_CPU_WORKERS`.
- More machines: set `STUDIO_DATABASE_URL` to Postgres and put `data/` on shared storage. The code avoids
  SQLite-only SQL, but Postgres has not been tested yet and needs its driver installed.
- New platform: add one class in `publishing/` and register it. Same pattern for voices and visuals.

## Next, in the order I would do them

1. Connect one real channel per platform and post an unlisted/test video.
2. Schema migrations (Alembic) before the first schema change with real data.
3. Run at login (launchd), or move to an always-on machine. Posts only go out while it is running.
4. AI image/video visuals as a provider (fal, Replicate).
5. Per-video cost tracking, A/B hooks, TikTok.
