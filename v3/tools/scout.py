#!/usr/bin/env python3
"""الكشّاف (v3، دور 2): كل خميس. قراية بس.
المضاعف = مشاهدات الفيديو ÷ وسيط آخر 20 فيديو في قناته هو. القناة اللي أقل من 8 فيديوهات، أو وسيطها أقل من 100 مشاهدة، بتتشال. مافيش ترتيب بالمشاهدات الخام.
المصدر: YouTube Data API (YT_API_KEY، أو توكن OAuth فيه youtube.readonly) ← yt-dlp على الصفحات العامة ← قايمة يدوية (--manual rows.json بنفس الشكل).
usage: scout.py [YYYY-MM-DD] [--manual rows.json]  → v3/تقارير/كشّاف_<date>.json/.md (الجزء الرقمي؛ الهوك والبنا والأفكار بيتكتبوا بعد القراية)"""
import datetime as dt, json, os, pathlib, re, statistics as st, subprocess, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
ROOT = pathlib.Path(__file__).resolve().parents[2]; OUT = ROOT / "v3/تقارير"
N, MIN_VIDEOS, KEEP, MULT = 20, 8, 8, 3.0
MIN_MEDIAN = 100  # قناة وسيطها 2 مشاهدة: 3× فيها يعني 6 مشاهدات، ده ضوضاء مش كشف (27/12)


def api_headers():
    if os.environ.get("YT_API_KEY"): return {}, {"key": os.environ["YT_API_KEY"]}
    if os.environ.get("YT_REFRESH_TOKEN"):
        sys.path.insert(0, str(ROOT / "scripts")); import youtube
        return {"Authorization": f"Bearer {youtube.access_token()}"}, {}
    return None


def api(path, q, auth):
    h, k = auth
    return json.load(urllib.request.urlopen(urllib.request.Request(f"https://www.googleapis.com/youtube/v3/{path}?" + urllib.parse.urlencode({**q, **k}), headers=h), timeout=60))


def via_api(ch, auth):
    u = urllib.parse.unquote(ch["url"]); q = {"part": "contentDetails"}
    q.update({"id": u.rsplit("/", 1)[1]} if "/channel/" in u else {"forHandle": u.rsplit("/", 1)[1]})
    up = api("channels", q, auth)["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids = [i["contentDetails"]["videoId"] for i in api("playlistItems", {"part": "contentDetails", "playlistId": up, "maxResults": N}, auth)["items"]]
    return [{"id": v["id"], "title": v["snippet"]["title"], "views": int(v["statistics"].get("viewCount", 0)), "date": v["snippet"]["publishedAt"][:10]}
            for v in api("videos", {"part": "snippet,statistics", "id": ",".join(ids)}, auth)["items"]]


def shorts_page(url):
    """تاب الشورتس: yt-dlp بيجيب الأسماء من غير المشاهدات (27/12)، فبنقراها من نفس الصفحة العامة."""
    req = urllib.request.Request(urllib.parse.quote(urllib.parse.unquote(url), safe=":/@") + "/shorts?hl=en&gl=US", headers={"Accept-Language": "en-US,en", "User-Agent": "Mozilla/5.0"})
    html = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")
    out, seen = [], set()
    for label, vid in re.findall(r'"accessibilityText":"((?:[^"\\]|\\.)*?) - play Short".*?"videoId":"([\w-]{11})"', html, re.S):
        m = re.search(r"([\d.,]+)\s*(thousand|million|billion|[KMB])?\s+views?$", label)
        if not m or vid in seen: continue
        seen.add(vid); n = float(m[1].replace(",", "")) * {"thousand": 1e3, "K": 1e3, "million": 1e6, "M": 1e6, "billion": 1e9, "B": 1e9}.get(m[2], 1)
        out.append({"id": vid, "title": json.loads('"' + label[:m.start()].rstrip(", ") + '"'), "views": round(n), "tab": "shorts"})
    return out[:N]


def via_ytdlp(ch):
    """الشورتس والفيديوهات تابين منفصلين: بناخد التاب اللي فيه عدد أكبر (شكل واحد = وسيط عادل)."""
    best = shorts_page(ch["url"])
    for tab in ("videos",):
        r = subprocess.run([sys.executable, "-m", "yt_dlp", "--flat-playlist", "-J", "--playlist-end", str(N), f"{ch['url']}/{tab}"], capture_output=True, text=True, timeout=120)
        try: ent = [e for e in (json.loads(r.stdout or "{}") or {}).get("entries") or [] if e]
        except json.JSONDecodeError: ent = []
        rows = [{"id": e["id"], "title": e.get("title") or "", "views": e.get("view_count"), "tab": tab} for e in ent if e.get("view_count") is not None]
        if len(rows) > len(best): best = rows
        if not ent and r.stderr: ch.setdefault("errors", []).append(r.stderr.strip().splitlines()[-1][:160])
    return best


def fetch(ch, auth):
    ch = dict(ch)
    for name, fn in ([("data_api", lambda: via_api(ch, auth))] if auth else []) + [("yt-dlp", lambda: via_ytdlp(ch))]:
        try:
            ch["videos"] = fn(); ch["source"] = name
            if ch["videos"]: return ch
        except Exception as e: ch.setdefault("errors", []).append(f"{name}: {str(e)[:120]}")
    ch.setdefault("videos", []); return ch


def rank(chs):
    ok, dropped, vids = [], [], []
    for c in chs:
        if len(c["videos"]) < MIN_VIDEOS: dropped.append({"name": c["name"], "n": len(c["videos"]), "errors": c.get("errors", [])}); continue
        if len(ok) >= KEEP: dropped.append({"name": c["name"], "n": len(c["videos"]), "errors": ["احتياطي: كملنا 8"]}); continue
        med = st.median(v["views"] for v in c["videos"])
        if med < MIN_MEDIAN: dropped.append({"name": c["name"], "n": len(c["videos"]), "errors": [f"وسيطها {med:g} مشاهدة (أقل من {MIN_MEDIAN})"]}); continue
        ok.append({k: c[k] for k in ("name", "url", "lang", "source")} | {"n": len(c["videos"]), "median_views": med})
        vids += [dict(v, channel=c["name"], channel_median=med, multiple=round(v["views"] / med, 2)) for v in c["videos"] if med]
    vids.sort(key=lambda v: -v["multiple"])
    return ok, dropped, vids


def main():
    a = sys.argv[1:]; man = a[a.index("--manual") + 1] if "--manual" in a else None
    day = next((x for x in a if re.fullmatch(r"\d{4}-\d\d-\d\d", x)), dt.date.today().isoformat())
    if man: chs = [dict(c, source="manual") for c in json.load(open(man, encoding="utf-8"))]
    else:
        src = json.loads((ROOT / "v3/data/channels.json").read_text("utf-8"))
        try: auth = api_headers()
        except Exception as e: auth = None; print("API auth failed:", str(e)[:100])
        with ThreadPoolExecutor(4) as ex: chs = list(ex.map(lambda c: fetch(c, auth), src))
    ok, dropped, vids = rank(chs); top = [v for v in vids if v["multiple"] >= MULT][:5]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"كشّاف_{day}.json").write_text(json.dumps({"date": day, "channels": ok, "dropped": dropped, "top5_3x": top, "all": vids}, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print(json.dumps({"channels": ok, "dropped": dropped, "top": top or vids[:5], "n_3x": sum(v["multiple"] >= MULT for v in vids)}, ensure_ascii=False, indent=1))


if __name__ == "__main__": main()
