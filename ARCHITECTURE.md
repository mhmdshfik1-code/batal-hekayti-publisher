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

## Weekly «النجاح يتعاد» (every Friday, rule from Mohamed 2026-12-15)
Data: `publish.py insights` (Instagram 72h snapshot → `insights.csv`) + `publish.py stats` (Facebook video_insights → public counts fallback; YouTube Data API statistics → needs `youtube.readonly` or `YT_API_KEY`, upload-only token gives 403 → `stats.csv`). TikTok/Buffer: not set up yet.
Ranking: `scripts/success_repeat.py` (pure, no network) → `متابعة/النجاح_يتعاد/<date>.md/.json`.
- Window: posts of the last 14 days aged ≥72h (72h snapshot only, so posts are comparable).
- Score = (shares×3 + saved×2 + comments×1.5 + likes×0.5) ÷ views × 1000; × (0.5 + completion) when completion is known (IG avg watch ÷ video length, capped at 1).
- Drop posts under 10% of their platform's mean views. Top 3 / bottom 3 distinct reels.
- Fewer than 10 posts or 7 publishing days → baseline only + date of the first real comparison.
- Views zero/oddly low → check delivery first (token, app mode, privacy, Business account, silently rejected posts), no analysis.
Then (Claude weekly scheduled task, Friday 22:47 Cairo): why each top/bottom won/lost → `متابعة/مكتبة_الكسبانين.md` (accumulates; a pattern losing 3 weeks in a row → «مايتعملش تاني»).
Variants (30/70): 30% of next week = variants of winners, 70% new. Per winner 3 variants: (a) same idea new hook, (b) same hook/template new topic, (c) part 2 / reply to best comment / same situation other character or place. Never re-post the same video or caption. Variants enter `queue.json` (`variant_of`, `variant_kind`) through normal production and auto-publish, no approval. Existing v1 items are never edited.
Fixed rules for variants: no music/rhythm/melody (approved comic SFX only), AI disclosure in every caption, no brand or real client name/number, project characters + Egyptian dialect + clean comedy, Sulafat voice until Mohamed picks, zero budget, numbers by code or marked «تقدير».
Report: one line on the board status page; notify Mohamed only for a step from him or a delivery problem.
