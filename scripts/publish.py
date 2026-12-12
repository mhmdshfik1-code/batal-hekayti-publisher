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
CAIRO = dt.timezone(dt.timedelta(hours=2))  # Egypt has no DST in Dec–Apr; we only use the date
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


def token():
    t = os.environ.get("IG_TOKEN", "").strip()
    if not t and not DRY:
        sys.exit("IG_TOKEN missing")
    if FB and t:  # accept a user token too: swap it for the Page token of the linked page
        try:
            accs = http("GET", f"{API}/me/accounts", {"fields": "name,access_token,instagram_business_account", "access_token": t})
            pages = [a for a in accs.get("data", []) if a.get("instagram_business_account")]
            if pages:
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


def publish_reel(tok, uid, item):
    video = ROOT / item["video"]
    size = video.stat().st_size
    # 1) resumable container (no public hosting needed)
    c = http("POST", f"{API}/{uid}/media", {
        "media_type": "REELS", "upload_type": "resumable", "caption": caption_of(item),
        "share_to_feed": "true", "thumb_offset": str(item.get("thumb_offset_ms", 1500)),
        "access_token": tok})
    cid, uri = c["id"], c.get("uri") or f"https://rupload.facebook.com/ig-api-upload/v24.0/{c['id']}"
    # 2) upload bytes
    http("POST", uri, data=video.read_bytes(), headers={
        "Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(size)}, timeout=600)
    # 3) wait for processing (max ~5 min)
    for _ in range(30):
        st = http("GET", f"{API}/{cid}", {"fields": "status_code,status", "access_token": tok})
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"container {cid} {st}")
        time.sleep(10)
    else:
        raise RuntimeError(f"container {cid} not ready after 5 min")
    # 4) publish
    m = http("POST", f"{API}/{uid}/media_publish", {"creation_id": cid, "access_token": tok})
    return m["id"]


def media_info(tok, mid):
    return http("GET", f"{API}/{mid}", {
        "fields": "id,permalink,media_product_type,media_type,timestamp", "access_token": tok})


def cmd_publish():
    q, log = load(QUEUE, []), load(LOG, [])
    today = dt.datetime.now(CAIRO).date().isoformat()
    if any(e.get("date") == today and e.get("ok") for e in log):
        print("already published today:", today); return
    due = [i for i in q if i.get("status") == "queued" and i["date"] <= today]
    if not due:
        print("nothing due — QUEUE EMPTY?" if not any(i.get("status") == "queued" for i in q) else "nothing due today")
        return
    item = due[0]
    left = sum(1 for i in q if i.get("status") == "queued") - 1
    if DRY:
        caption_of(item); print("DRY would publish", item["id"], item["video"], "| left after:", left); return
    if not os.environ.get("IG_TOKEN", "").strip():
        print("::warning::IG_TOKEN not set yet — skipping (setup not finished)"); return
    tok = token(); uid = ig_user_id(tok)
    entry = {"date": today, "id": item["id"], "at": dt.datetime.utcnow().isoformat(timespec="seconds") + "Z"}
    try:
        mid = publish_reel(tok, uid, item)
        info = media_info(tok, mid)
        entry.update(ok=True, media_id=mid, permalink=info.get("permalink"), type=info.get("media_product_type"))
        item["status"] = "published"; item["permalink"] = info.get("permalink")
        print("PUBLISHED", item["id"], info.get("permalink"))
    except Exception as e:  # keep item queued so tomorrow retries; fail the job so GitHub emails
        entry.update(ok=False, error=str(e)[:500])
        print("FAILED", e)
    log.append(entry); save(LOG, log); save(QUEUE, q)
    if left < 4:
        print(f"WARNING: only {left} items left in queue")
    if not entry["ok"]:
        sys.exit(1)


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


def cmd_refresh():
    if FB:
        print("page token from a long-lived user token does not expire — nothing to refresh"); return
    tok = token()
    r = http("GET", "https://graph.instagram.com/refresh_access_token",
             {"grant_type": "ig_refresh_token", "access_token": tok})
    days = round(r.get("expires_in", 0) / 86400, 1)
    pathlib.Path(os.environ.get("NEW_TOKEN_FILE", "/tmp/new_token")).write_text(r["access_token"])
    print("token refreshed, valid days:", days)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    {"publish": cmd_publish, "verify": cmd_verify, "refresh": cmd_refresh}[args[0] if args else "publish"]()
