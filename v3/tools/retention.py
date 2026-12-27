#!/usr/bin/env python3
"""محلل الاحتفاظ (v3، دور 8): بالثانية مش بالمتوسط.
  retention.py youtube  → منحنى الاحتفاظ من YouTube Analytics API لكل فيديو (طلب لكل فيديو) → yt_retention.json
                          محتاج scope: yt-analytics.readonly في YT_REFRESH_TOKEN. من غيره بيسجّل السبب ويكمّل.
  retention.py report [YYYY-MM-DD] → v3/تقارير/محلل_<date>.md/.json (من غير نت)
إنستجرام مالوش منحنى: متوسط ثواني المشاهدة ← الجملة اللي عند الثانية دي. المتوسط مش لحظة الخروج بالظبط (فيه ناس بتعيد وناس بتقلب أول ثانية).
التوقيتات من v3/data/transcripts.json (محسوبة من ملفات الصوت النهائية، مش تفريغ تقريبي)."""
import csv, datetime as dt, json, os, pathlib, statistics as st, sys, urllib.parse, urllib.request, urllib.error
ROOT = pathlib.Path(__file__).resolve().parents[2]
TX = ROOT / "v3/data/transcripts.json"; YT = ROOT / "yt_retention.json"; OUT = ROOT / "v3/تقارير"


def load(p, d): return json.loads(p.read_text("utf-8")) if p.exists() else d


def line_at(tx, sec):
    """آخر جملة بدأت قبل الثانية دي أو عندها."""
    cur = tx["lines"][0]
    for l in tx["lines"]:
        if l["start"] <= sec: cur = l
    return cur


def curve_stats(rows, dur):
    """rows = [(elapsedRatio, watchRatio)] → الخسارة لحد ث3 (نقط مئوية من أول نقطة)، وأكبر وقعة بعد ث3 بين نقطتين ورا بعض."""
    pts = sorted((r[0] * dur, r[1]) for r in rows)
    if len(pts) < 5: return None
    at3 = [w for t, w in pts if t <= 3] or [pts[0][1]]
    drops = [(pts[i][1] - pts[i + 1][1], pts[i + 1][0]) for i in range(len(pts) - 1) if pts[i + 1][0] > 3]
    d, t = max(drops)
    return {"lost_first_3s": round(100 * (pts[0][1] - at3[-1]), 1), "biggest_drop": round(100 * d, 1), "drop_at_s": round(t, 1)}


def youtube():
    sys.path.insert(0, str(ROOT / "scripts")); import youtube as yt
    log = load(ROOT / "log.json", []); out = load(YT, {}); tx = load(TX, {})
    try: hdr = {"Authorization": f"Bearer {yt.access_token()}"}
    except Exception as e: print("no YouTube token:", str(e)[:120]); return
    today = dt.date.today().isoformat()
    for e in log:
        if not e.get("yt_ok"): continue
        q = urllib.parse.urlencode({"ids": "channel==MINE", "startDate": e["date"], "endDate": today, "dimensions": "elapsedVideoTimeRatio",
                                    "metrics": "audienceWatchRatio,relativeRetentionPerformance", "filters": f"video=={e['yt_id']}"})
        try:
            r = json.load(urllib.request.urlopen(urllib.request.Request("https://youtubeanalytics.googleapis.com/v2/reports?" + q, headers=hdr), timeout=60))
            rows = r.get("rows") or []
            out[e["id"]] = {"read_at": today, "rows": rows, **({"stats": curve_stats(rows, tx[e["id"]]["video_s"])} if e["id"] in tx else {})}
            print(e["id"], len(rows), "points")
        except urllib.error.HTTPError as ex:
            msg = ex.read().decode("utf-8", "replace")
            print(f"Analytics {ex.code}: {msg[:200]}")
            if ex.code in (401, 403):
                print("::warning::YouTube Analytics مش متاح (الصلاحية أو الـ API مش متفعّل)"); return
    YT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")


def ig_rows():
    tx = load(TX, {}); rows = []
    for r in csv.DictReader((ROOT / "insights.csv").open(encoding="utf-8")):
        a = r.get("ig_reels_avg_watch_time_72h") or r.get("ig_reels_avg_watch_time_24h")
        if not a or r["reel"] not in tx: continue
        t = tx[r["reel"]]; s = float(a) / 1000; l = line_at(t, s); i = t["lines"].index(l) + 1
        rows.append({"reel": r["reel"], "date": r["date"], "views": int(float(r.get("views_72h") or r.get("views_24h") or 0)), "avg_s": round(s, 1),
                     "video_s": t["video_s"], "line_no": i, "line": l["text"], "first_line_ends_s": t["lines"][0]["end"], "ask_at_s": t["lines"][-1]["start"],
                     "comments": int(float(r.get("comments_72h") or r.get("comments_24h") or 0))})
    return rows


def report(day):
    rows = ig_rows(); med = lambda k: round(st.median(x[k] for x in rows), 1)
    acc = [x for x in csv.DictReader((ROOT / "account.csv").open(encoding="utf-8")) if x["followers"] != ""]
    last10 = rows[-10:]; f = int(acc[-1]["followers"])
    ids = {x["date"]: int(x["followers"]) for x in acc}; base = ids.get(last10[0]["date"], int(acc[0]["followers"]))
    k = {"date": day, "reels": len(rows), "median_avg_watch_s": med("avg_s"), "mean_avg_watch_s": round(st.mean(x["avg_s"] for x in rows), 1),
         "median_first_line_ends_s": med("first_line_ends_s"), "median_ask_at_s": med("ask_at_s"), "views_total": sum(x["views"] for x in rows),
         "reached_ask_on_average": sum(x["avg_s"] >= x["ask_at_s"] for x in rows), "comments_total": sum(x["comments"] for x in rows),
         "followers": f, "followers_per_10_reels": round((f - base) / len(last10) * 10, 1), "reels_rows": rows,
         "youtube": {i: v.get("stats") for i, v in load(YT, {}).items() if v.get("stats")}}
    md = [f"# المحلل — {day}", "", f"- {k['reels']} ريل ليهم أرقام على إنستجرام. وسيط ثواني المشاهدة **{k['median_avg_watch_s']} ث** (متوسط {k['mean_avg_watch_s']}).",
          f"- السطر الأول بيخلص عند {k['median_first_line_ends_s']} ث، والطلب بييجي عند {k['median_ask_at_s']} ث (وسيط). عدد الريلز اللي متوسط مشاهدتها وصل للطلب: **{k['reached_ask_on_average']} من {k['reels']}**.",
          f"- المشاهدات {k['views_total']:,}، والكومنتات {k['comments_total']}، والمتابعين {k['followers']} (متابع لكل 10 ريلز: {k['followers_per_10_reels']}).", "",
          "| ريل | مشاهدات | متوسط ث | طول الفيديو | الطلب عند | الجملة عند ثانية المتوسط |", "|---|---|---|---|---|---|"]
    md += [f"| {x['reel']} | {x['views']:,} | {x['avg_s']} | {x['video_s']} | {x['ask_at_s']} | (سطر {x['line_no']}) {x['line']} |" for x in rows]
    md += ["", "## يوتيوب (منحنى بالثانية)"]
    md += [f"- {i}: خسرنا {s['lost_first_3s']} نقطة في أول 3 ث، وأكبر وقعة {s['biggest_drop']} نقطة عند ث {s['drop_at_s']}: «{line_at(load(TX, {})[i], s['drop_at_s'])['text']}»" for i, s in k["youtube"].items()] \
        or ["- مش متاح: التوكن الحالي بيرفع بس. محتاج موافقة جديدة بصلاحية yt-analytics.readonly (`scripts/yt_oauth.py url`)."]
    md += ["", "حدود الرقم: متوسط المشاهدة مش لحظة الخروج بالظبط، فالجملة «مؤشر». الحكم الدقيق من منحنى يوتيوب لما يتفتح."]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"محلل_{day}.md").write_text("\n".join(md) + "\n", "utf-8"); (OUT / f"محلل_{day}.json").write_text(json.dumps(k, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    if sys.argv[1:2] == ["youtube"]: youtube()
    else: report(sys.argv[2] if len(sys.argv) > 2 else dt.date.today().isoformat())
