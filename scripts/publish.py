#!/usr/bin/env python3
"""Daily Instagram Reel publisher for Batal Hekayti.

Uses "Instagram API with Instagram Login" (graph.instagram.com) — no Facebook Page.
Secrets (env only, never in files): IG_TOKEN. Optional: IG_USER_ID.

Usage:
  publish.py publish   -> publish the next due item in queue.json (max 1/day)
  publish.py verify    -> check the last published post is public (permalink + media type)
  publish.py refresh   -> refresh the 60-day token, print new token to $GITHUB_OUTPUT-safe file
  publish.py --dry-run publish
"""
import json, os, sys, time, datetime as dt, pathlib, urllib.request, urllib.parse, urllib.error

# default: Facebook Login path (Page-linked IG Business). IG_API=https://graph.instagram.com/v24.0 for Instagram Login.
API = os.environ.get("IG_API", "").strip() or "https://graph.facebook.com/v24.0"
FB = "graph.facebook.com" in API
ROOT = pathlib.Path(__file__).resolve().parent.parent
QUEUE = ROOT / "queue.json"
LOG = ROOT / "log.json"
from zoneinfo import ZoneInfo
CAIRO = ZoneInfo("Africa/Cairo")  # handles Egypt DST (2026: Apr 24 – Oct 30)
EXP_START = dt.date(2026, 12, 12)   # slot experiment: day 0 = 21:00, then alternate 13:00 / 21:00 for 14 days
EXP_DAYS = 14
EARLY_MIN, ON_TIME_MIN = 330, 30    # GitHub cron fires late/skips (measured 4 of 12 runs, 0 near a slot) -> any run up to 5.5h early waits for the slot; >30 min late = not counted
ACCOUNT = ROOT / "account.csv"
LATE_MAX_MIN = 120
INSIGHTS = ROOT / "insights.csv"
EXTRA_COLS = ["likes", "comments", "saved", "shares", "total_interactions", "ig_reels_avg_watch_time"]
EXTRA_METRICS = ",".join(["views", "reach"] + EXTRA_COLS)
REPO = os.environ.get("GITHUB_REPOSITORY", "mhmdshfik1-code/batal-hekayti-publisher")
RAW = f"https://raw.githubusercontent.com/{REPO}/main/"  # repo is public → covers are reachable by Meta
DRY = "--dry-run" in sys.argv


def http(method, url, params=None, data=None, headers=None, timeout=300):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        raise RuntimeError(f"{method} {url.split('?')[0]} -> {e.code}: {body[:500]}")


PAGE = {}


def token():
    t = os.environ.get("IG_TOKEN", "").strip()
    if not t and not DRY:
        sys.exit("IG_TOKEN missing")
    if FB and t:  # accept a user token too: swap it for the Page token of the linked page
        try:
            accs = http("GET", f"{API}/me/accounts", {"fields": "id,name,access_token,instagram_business_account", "access_token": t})
            pages = [a for a in accs.get("data", []) if a.get("instagram_business_account")]
            if pages:
                PAGE.update(id=pages[0]["id"], token=pages[0]["access_token"])
                return pages[0]["access_token"]
        except RuntimeError:
            pass  # already a Page token (me/accounts not valid on a page)
    return t


def ig_user_id(tok):
    uid = os.environ.get("IG_USER_ID", "").strip()
    if uid:
        return uid
    if FB:  # page token -> page -> instagram_business_account
        pg = http("GET", f"{API}/me", {"fields": "instagram_business_account", "access_token": tok})
        return pg["instagram_business_account"]["id"]
    me = http("GET", f"{API}/me", {"fields": "user_id,username", "access_token": tok})
    return me["user_id"]


def load(p, default):
    return json.loads(p.read_text("utf-8")) if p.exists() else default


def save(p, obj):
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", "utf-8")


def caption_of(item):
    cap = item["caption"].strip()
    # AI disclosure is mandatory on every post
    if "الذكاء الاصطناعي" not in cap:
        sys.exit(f"{item['id']}: caption has no AI disclosure — refusing to publish")
    return cap


def _container(tok, uid, item, mode):
    params = {"media_type": "REELS", "caption": caption_of(item), "share_to_feed": "true", "access_token": tok}
    has_cover = item.get("cover") and (ROOT / item["cover"]).exists()
    if mode in ("resumable_cover", "url_cover") and has_cover:
        params["cover_url"] = RAW + item["cover"]
    else:
        params["thumb_offset"] = str(item.get("thumb_offset_ms", 1500))
    if mode == "url_cover":
        params["video_url"] = RAW + item["video"]
        return http("POST", f"{API}/{uid}/media", params)["id"]
    params["upload_type"] = "resumable"
    c = http("POST", f"{API}/{uid}/media", params)
    video = ROOT / item["video"]
    uri = c.get("uri") or f"https://rupload.facebook.com/ig-api-upload/v24.0/{c['id']}"
    http("POST", uri, data=video.read_bytes(), headers={
        "Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(video.stat().st_size)}, timeout=600)
    return c["id"]


def _wait(tok, cid):
    for _ in range(30):
        st = http("GET", f"{API}/{cid}", {"fields": "status_code,status", "access_token": tok})
        if st.get("status_code") == "FINISHED":
            return
        if st.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"container {cid} {st}")
        time.sleep(10)
    raise RuntimeError(f"container {cid} not ready after 5 min")


def publish_reel(tok, uid, item):
    """Try: public URL+cover -> resumable+cover -> resumable+frame thumbnail. Records which path worked."""
    errs = []
    for mode in ("url_cover", "resumable_cover", "resumable_frame"):  # url_cover worked 13/12; resumable+cover 400s
        try:
            cid = _container(tok, uid, item, mode); _wait(tok, cid)
            m = http("POST", f"{API}/{uid}/media_publish", {"creation_id": cid, "access_token": tok})
            item["ig_mode"] = mode
            if errs: print("IG fallback used:", mode, "| earlier:", errs)
            return m["id"]
        except RuntimeError as e:
            errs.append(f"{mode}: {str(e)[:200]}"); print("IG attempt failed:", errs[-1])
    raise RuntimeError(" || ".join(errs))


def fb_publish(item):
    """Same reel on the Facebook Page (needs pages_manage_posts). Never blocks Instagram."""
    if not PAGE.get("id"):
        raise RuntimeError("no page token (IG_TOKEN must be a user token with pages_show_list)")
    video = ROOT / item["video"]; b = "----batal" + str(int(time.time()))
    parts = []
    for k, v in (("description", caption_of(item)), ("published", "true"), ("access_token", PAGE["token"])):
        parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    parts.append(f'--{b}\r\nContent-Disposition: form-data; name="source"; filename="reel.mp4"\r\nContent-Type: video/mp4\r\n\r\n'.encode())
    body = b"".join(parts) + video.read_bytes() + b"\r\n"
    if item.get("cover") and (ROOT / item["cover"]).exists():  # custom thumbnail on the Page video
        body += (f'--{b}\r\nContent-Disposition: form-data; name="thumb"; filename="cover.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'.encode()
                 + (ROOT / item["cover"]).read_bytes() + b"\r\n")
    body += f"--{b}--\r\n".encode()
    host = API.replace("graph.facebook.com", "graph-video.facebook.com")
    r = http("POST", f"{host}/{PAGE['id']}/videos", data=body,
             headers={"Content-Type": f"multipart/form-data; boundary={b}"}, timeout=600)
    vid = r["id"]; link = None
    for _ in range(12):  # permalink appears after processing
        try:
            link = http("GET", f"{API}/{vid}", {"fields": "permalink_url", "access_token": PAGE["token"]}).get("permalink_url")
        except RuntimeError:
            link = None
        if link: break
        time.sleep(10)
    if link and link.startswith("/"): link = "https://www.facebook.com" + link
    return vid, link


def first_comment(tok, media_id, text):
    """v3: the free gift goes in our own first comment (no "comment WORD" ask: Meta demotes comment baiting).
    Needs instagram_manage_comments / pages_manage_engagement; without them it only records the error."""
    return http("POST", f"{API}/{media_id}/comments", {"message": text, "access_token": tok}).get("id")


def media_info(tok, mid):
    return http("GET", f"{API}/{mid}", {
        "fields": "id,permalink,media_product_type,media_type,timestamp", "access_token": tok})


def slot_for(day):
    d = (day - EXP_START).days
    if 0 <= d < EXP_DAYS:
        return (21 if d % 2 == 0 else 13), True
    cfg = load(ROOT / "slot.json", {"hour": 21})
    return cfg["hour"], False


def published_elsewhere(today):
    """re-read log.json from origin right before posting (16/12: two runs waited in parallel and r04 went out twice)."""
    import subprocess
    try:
        subprocess.run(["git", "fetch", "-q", "origin", "main"], cwd=ROOT, check=True, timeout=60)
        remote = json.loads(subprocess.check_output(["git", "show", "origin/main:log.json"], cwd=ROOT, timeout=30))
    except Exception as e:
        print("::warning::could not re-check remote log:", e); return False
    return any(e.get("date") == today and e.get("ok") for e in remote)


def cmd_publish():
    q, log = load(QUEUE, []), load(LOG, [])
    now = dt.datetime.now(CAIRO); today = now.date().isoformat()
    hour, in_exp = slot_for(now.date())
    slot = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    mins = (now - slot).total_seconds() / 60
    if any(e.get("date") == today and e.get("ok") for e in log):
        print("already published today:", today); return
    if "--now" not in sys.argv:
        if mins < -EARLY_MIN:
            print(f"not slot time yet (slot {hour}:00 Cairo, now {now:%H:%M})"); return
        # slot passed and nothing published today -> publish late (flagged, not counted) so no day stays empty
        if mins > LATE_MAX_MIN:  # posting near midnight wastes the reel; it stays queued for the next slot
            print(f"slot {hour}:00 missed by {mins:.0f} min (> {LATE_MAX_MIN}) — keep queued for next slot"); return
        if mins < 0:
            time.sleep(-mins * 60); now = dt.datetime.now(CAIRO); mins = (now - slot).total_seconds() / 60
    if published_elsewhere(today):  # another run (late GitHub cron + dispatch) may have posted while we waited
        print("already published today by another run:", today); return
    due = [i for i in q if i.get("status") == "queued" and i["date"] <= today]
    if not due:
        print("nothing due — QUEUE EMPTY?" if not any(i.get("status") == "queued" for i in q) else "nothing due today")
        return
    # A/B days are fixed: a v2 item on its own date goes first even if v1 is a day behind (v1 just shifts a day)
    due.sort(key=lambda i: 0 if i.get("variant") == "v2" and i["date"] == today else 1)
    item = due[0]
    left = sum(1 for i in q if i.get("status") == "queued") - 1
    if DRY:
        caption_of(item); print("DRY would publish", item["id"], item["video"], "| left after:", left); return
    if not os.environ.get("IG_TOKEN", "").strip():
        print("::warning::IG_TOKEN not set yet — skipping (setup not finished)"); return
    tok = token(); uid = ig_user_id(tok)
    entry = {"date": today, "id": item["id"], "at": dt.datetime.utcnow().isoformat(timespec="seconds") + "Z",
             "slot": f"{hour}:00", "exp": in_exp, "late_min": round(max(mins, 0)),
             "counted": in_exp and mins <= ON_TIME_MIN and "--now" not in sys.argv}
    try:
        mid = publish_reel(tok, uid, item)
        info = media_info(tok, mid)
        entry.update(ig_mode=item.get("ig_mode"))
        entry.update(ok=True, media_id=mid, permalink=info.get("permalink"), type=info.get("media_product_type"))
        item["status"] = "published"; item["permalink"] = info.get("permalink")
        print("PUBLISHED", item["id"], info.get("permalink"))
        if os.environ.get("FB_PAGE", "on") == "on":
            try:
                vid, link = fb_publish(item)
                entry.update(fb_ok=True, fb_video_id=vid, fb_permalink=link); item["fb_permalink"] = link
                print("FB PUBLISHED", link)
            except Exception as fe:
                entry.update(fb_ok=False, fb_error=str(fe)[:400]); print("FB FAILED (Instagram not affected):", fe)
        if item.get("first_comment"):
            for key, m, t in (("ig", mid, tok), ("fb", entry.get("fb_video_id"), PAGE.get("token"))):
                if not (m and t): continue
                try: entry[f"{key}_comment_ok"] = bool(first_comment(t, m, item["first_comment"]))
                except Exception as ce:
                    entry[f"{key}_comment_ok"] = False; print(f"{key} first comment failed (post not affected):", str(ce)[:200])
        if os.environ.get("YT_REFRESH_TOKEN"):
            try:
                sys.path.insert(0, str(ROOT / "scripts")); import youtube
                yid, ylink, ystat = youtube.upload(item)
                entry.update(yt_ok=True, yt_id=yid, yt_link=ylink, yt_privacy=ystat); print("YT", ylink, ystat)
            except Exception as ye:
                entry.update(yt_ok=False, yt_error=str(ye)[:400]); print("YT FAILED (others not affected):", ye)
    except Exception as e:  # keep item queued so tomorrow retries; fail the job so GitHub emails
        entry.update(ok=False, error=str(e)[:500])
        print("FAILED", e)
    log.append(entry); save(LOG, log); save(QUEUE, q)
    if left < 4:
        print(f"WARNING: only {left} items left in queue")
    if not entry["ok"]:
        sys.exit(1)
    if "invalid_grant" in entry.get("yt_error", ""):
        print("::error::YouTube token revoked/expired (invalid_grant) — Instagram/Facebook were published; renew YT_REFRESH_TOKEN")
        sys.exit(2)  # fails the job after saving -> GitHub emails the owner


def cmd_verify():
    log = load(LOG, [])
    ok = [e for e in log if e.get("ok")]
    if not ok:
        print("no published posts yet"); return
    if not os.environ.get("IG_TOKEN", "").strip():
        return
    tok = token(); last = ok[-1]
    info = media_info(tok, last["media_id"])
    # a media object with a permalink and REELS type is live/public on a public business account
    good = bool(info.get("permalink")) and info.get("media_product_type") in ("REELS", "FEED")
    print(json.dumps({"verified": good, **info}, ensure_ascii=False))
    if not good:
        sys.exit(1)


def cmd_insights():
    """views/reach at 24h and 72h per reel -> insights.csv (needs instagram_manage_insights)."""
    import csv
    log = load(LOG, []); rows = {}
    if INSIGHTS.exists():
        for r in csv.DictReader(INSIGHTS.open(encoding="utf-8")): rows[r["media_id"]] = r
    if not os.environ.get("IG_TOKEN", "").strip(): return
    tok = None; now = dt.datetime.utcnow()
    for e in log:
        if not e.get("ok"): continue
        age_h = (now - dt.datetime.fromisoformat(e["at"].rstrip("Z"))).total_seconds() / 3600
        r = rows.setdefault(e["media_id"], {"reel": e["id"], "media_id": e["media_id"], "slot": e.get("slot", ""),
            "date": e["date"], "counted": e.get("counted", False), "views_24h": "", "reach_24h": "", "views_72h": "", "reach_72h": ""})
        for h in (24, 72):
            if age_h >= h and not r[f"views_{h}h"]:
                tok = tok or token()
                try:
                    vals = {}
                    for metric in (EXTRA_METRICS, "views,reach"):  # extra set first; fall back if Meta rejects one
                        try:
                            d = http("GET", f"{API}/{e['media_id']}/insights", {"metric": metric, "access_token": tok})
                            vals = {m["name"]: m["values"][0]["value"] for m in d.get("data", [])}; break
                        except RuntimeError as ex2:
                            print(f"insights {e['id']} metric set failed ({metric[:30]}…): {str(ex2)[:200]}")
                    if not vals: raise RuntimeError("no metrics")
                    r[f"views_{h}h"], r[f"reach_{h}h"] = vals.get("views", ""), vals.get("reach", "")
                    for k in EXTRA_COLS: r[f"{k}_{h}h"] = vals.get(k, "")
                    r[f"read_{h}h_at"] = now.isoformat(timespec="minutes")
                except RuntimeError as ex:
                    print(f"insights {e['id']} {h}h failed: {ex}")
    cols = ["reel", "media_id", "slot", "date", "counted", "views_24h", "reach_24h", "views_72h", "reach_72h", "read_24h_at", "read_72h_at"] \
        + [f"{k}_{h}h" for h in (24, 72) for k in EXTRA_COLS]
    with INSIGHTS.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, cols, extrasaction="ignore"); w.writeheader()
        for r in rows.values(): w.writerow({c: r.get(c, "") for c in cols})


def cmd_account():
    """daily account snapshot (followers, media count) -> account.csv; new followers/day = diff between rows."""
    import csv
    if not os.environ.get("IG_TOKEN", "").strip(): return
    today = dt.datetime.now(CAIRO).date().isoformat()
    if ACCOUNT.exists() and any(l.startswith(today + ",") for l in ACCOUNT.read_text(encoding="utf-8").splitlines()):
        print("account snapshot already taken today"); return
    tok = token(); uid = ig_user_id(tok)
    d = http("GET", f"{API}/{uid}", {"fields": "followers_count,follows_count,media_count", "access_token": tok})
    today = dt.datetime.now(CAIRO).date().isoformat()
    rows = list(csv.DictReader(ACCOUNT.open(encoding="utf-8"))) if ACCOUNT.exists() else []
    rows = [r for r in rows if r["date"] != today] + [{"date": today, "at": dt.datetime.utcnow().isoformat(timespec="minutes"),
        "followers": d.get("followers_count", ""), "media": d.get("media_count", "")}]
    with ACCOUNT.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, ["date", "at", "followers", "media"]); w.writeheader(); w.writerows(rows)
    print("account", rows[-1])


def cmd_decide():
    """after the 14-day test: median views_24h per slot; >=30% higher wins, else 21:00. An indicator, not a verdict."""
    import csv, statistics as st
    rows = [r for r in csv.DictReader(INSIGHTS.open(encoding="utf-8")) if r["counted"] == "True" and r["views_24h"]]
    by = {s: [int(r["views_24h"]) for r in rows if r["slot"] == s] for s in ("13:00", "21:00")}
    med = {s: (st.median(v) if v else None) for s, v in by.items()}
    a, b = med["13:00"], med["21:00"]
    win = "21:00"
    if a and b and a >= 1.3 * b: win = "13:00"
    res = {"n": {s: len(v) for s, v in by.items()}, "median_views_24h": med, "winner": win, "note": "مؤشر مش حكم نهائي (عينة صغيرة)"}
    print(json.dumps(res, ensure_ascii=False))
    if all(len(v) >= 5 for v in by.values()):
        save(ROOT / "slot.json", {"hour": int(win[:2]), "decided": res})


def cmd_refresh():
    if FB:
        print("page token from a long-lived user token does not expire — nothing to refresh"); return
    tok = token()
    r = http("GET", "https://graph.instagram.com/refresh_access_token",
             {"grant_type": "ig_refresh_token", "access_token": tok})
    days = round(r.get("expires_in", 0) / 86400, 1)
    pathlib.Path(os.environ.get("NEW_TOKEN_FILE", "/tmp/new_token")).write_text(r["access_token"])
    print("token refreshed, valid days:", days)


STATS = ROOT / "stats.csv"
STATS_COLS = ["platform", "reel", "post_id", "date", "read_at", "age_h", "views", "reach", "likes", "comments",
              "saved", "shares", "avg_watch_ms", "source", "error"]


def _fb_stats(vid, ptok):
    """Facebook Page reel/video: insights per metric (one bad metric never kills the rest) -> public counts fallback."""
    v, src = {}, []
    for name, key in (("blue_reels_play_count", "views"), ("fb_reels_total_plays", "views"), ("total_video_views", "views"),
                      ("post_impressions_unique", "reach"), ("total_video_impressions_unique", "reach"),
                      ("post_video_avg_time_watched", "avg_watch_ms"), ("total_video_avg_time_watched", "avg_watch_ms")):
        if v.get(key) not in (None, ""): continue
        try:
            d = http("GET", f"{API}/{vid}/video_insights", {"metric": name, "access_token": ptok})
            vals = [m["values"][0]["value"] for m in d.get("data", []) if m.get("values")]
            if vals and not isinstance(vals[0], dict): v[key] = vals[0]; src.append(name)
        except RuntimeError:
            pass
    try:  # bonus/fallback 2: public counts
        d = http("GET", f"{API}/{vid}", {"fields": "likes.summary(true).limit(0),comments.summary(true).limit(0),views", "access_token": ptok})
        v["likes"] = d.get("likes", {}).get("summary", {}).get("total_count", "")
        v["comments"] = d.get("comments", {}).get("summary", {}).get("total_count", "")
        if v.get("views") in (None, "") and d.get("views") is not None: v["views"] = d["views"]; src.append("public_views")
        src.append("public_counts")
    except RuntimeError as e:
        v["error"] = str(e)[:150]
    v["source"] = "+".join(src); return v


def _yt_stats(ids):
    """YouTube: Data API statistics (views/likes/comments). Needs youtube.readonly in YT_REFRESH_TOKEN or YT_API_KEY.
    The current token is upload-only -> expect 403; recorded as error, never fails the job."""
    out = {}
    try:
        q = {"part": "statistics", "id": ",".join(ids)}
        hdr = {}
        if os.environ.get("YT_API_KEY"):
            q["key"] = os.environ["YT_API_KEY"]
        else:
            sys.path.insert(0, str(ROOT / "scripts")); import youtube
            hdr = {"Authorization": f"Bearer {youtube.access_token()}"}
        d = http("GET", "https://www.googleapis.com/youtube/v3/videos", q, headers=hdr)
        for it in d.get("items", []):
            st = it.get("statistics", {})
            out[it["id"]] = {"views": st.get("viewCount", ""), "likes": st.get("likeCount", ""),
                             "comments": st.get("commentCount", ""), "source": "data_api"}
    except Exception as e:
        for i in ids: out[i] = {"error": str(e)[:150], "source": "none"}
    return out


def cmd_stats():
    """Facebook + YouTube numbers for posts >=72h old (one snapshot each) -> stats.csv. Instagram stays in insights.csv.
    Used by scripts/success_repeat.py (weekly «النجاح يتعاد»)."""
    import csv
    log = load(LOG, []); now = dt.datetime.utcnow()
    rows = {}
    if STATS.exists():
        for r in csv.DictReader(STATS.open(encoding="utf-8")): rows[(r["platform"], r["post_id"])] = r
    todo_fb, todo_yt = [], []
    for e in log:
        if not e.get("ok"): continue
        age_h = (now - dt.datetime.fromisoformat(e["at"].rstrip("Z"))).total_seconds() / 3600
        if age_h < 72: continue
        for plat, key in (("facebook", "fb_video_id"), ("youtube", "yt_id")):
            pid = e.get(key)
            if not pid: continue
            old = rows.get((plat, pid))
            if old and old.get("views") not in ("", None): continue  # one 72h+ snapshot per post
            (todo_fb if plat == "facebook" else todo_yt).append((e, pid, round(age_h)))
    if todo_fb and os.environ.get("IG_TOKEN", "").strip():
        token()
        for e, pid, age in todo_fb:
            v = _fb_stats(pid, PAGE.get("token") or os.environ["IG_TOKEN"])
            rows[("facebook", pid)] = {"platform": "facebook", "reel": e["id"], "post_id": pid, "date": e["date"],
                                       "read_at": now.isoformat(timespec="minutes"), "age_h": age, **v}
    if todo_yt and (os.environ.get("YT_REFRESH_TOKEN") or os.environ.get("YT_API_KEY")):
        got = _yt_stats([pid for _, pid, _ in todo_yt])
        for e, pid, age in todo_yt:
            rows[("youtube", pid)] = {"platform": "youtube", "reel": e["id"], "post_id": pid, "date": e["date"],
                                      "read_at": now.isoformat(timespec="minutes"), "age_h": age, **got.get(pid, {})}
    with STATS.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, STATS_COLS, extrasaction="ignore"); w.writeheader()
        for r in rows.values(): w.writerow({c: r.get(c, "") for c in STATS_COLS})
    print("stats rows:", len(rows), "| new fb:", len(todo_fb), "| new yt:", len(todo_yt))


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    {"publish": cmd_publish, "verify": cmd_verify, "refresh": cmd_refresh, "insights": cmd_insights, "decide": cmd_decide, "account": cmd_account, "stats": cmd_stats}[args[0] if args else "publish"]()
