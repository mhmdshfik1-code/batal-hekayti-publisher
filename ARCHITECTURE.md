# Batal Hekayti publisher — architecture

Public repo (approved 2026-12-12; scanned: no keys in history). All credentials live only in GitHub Secrets.

## Flow (one reel per day)
`publish-daily` (GitHub Actions, cron every 30 min 04:00–21:30 UTC; the first run ≤5.5h before the slot waits for it — GitHub fired only 4/12 crons on 12–14 Dec)
→ `scripts/publish.py publish` decides the Africa/Cairo slot (test 12–25 Dec: 21:00 / 13:00 alternating; then `slot.json`)
→ Instagram Reel (Graph API via Facebook Login, resumable upload, `cover_url` from raw.githubusercontent)
→ Facebook Page video (graph-video, custom `thumb`) — failure never blocks Instagram
→ YouTube Short (`scripts/youtube.py`, Data API v3, `selfDeclaredMadeForKids`, `containsSyntheticMedia`, 16:9 thumbnail) — failure never blocks others; `invalid_grant` fails the job → GitHub email
→ `verify` (permalink + REELS) → `insights` (views/reach/likes/comments/saved/shares/avg watch at 24h/72h → `insights.csv`) → `account` (followers once a day → `account.csv`) → commit `log.json`/`queue.json`.

## Content
`queue.json` (status `queued` / `needs_video` / `published`), `media/rNN.mp4`, `media/rNN_cover.jpg`, `media/rNN_cover_youtube.jpg`.
Reels are built outside the repo (studio `build_reel.py` + `make_cover.py`). Every caption carries the AI disclosure; publish refuses one without it.

## Secrets
IG_TOKEN (long-lived user token, ~60 days, renew before 1 Feb 2027), IG_USER_ID, YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN, GH_PAT (optional).

## Fallbacks
Scheduler: GitHub Actions → Cloudflare Workers Cron → Buffer queue.
YouTube auth (done 2026-12-12): Desktop OAuth client in an unverified app **In production** (home/privacy/terms on GitHub Pages `docs/`, Search Console verified) → refresh token has no expiry. Test upload unlisted stayed unlisted (no audit lock). Custom thumbnails need a phone-verified channel (403, non-blocking). Fallback: Buffer.
Pages: GitHub Pages → Cloudflare Pages.

## Minutes
Public repo: GitHub-hosted runners are free. (Private estimate was ≈ 687 min/month worst case.)
