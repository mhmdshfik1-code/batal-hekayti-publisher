#!/usr/bin/env python3
"""«النجاح يتعاد» — weekly ranking (every Friday). Pure: reads repo files only, no network.
Inputs: insights.csv (Instagram 72h snapshot), stats.csv (Facebook/YouTube 72h snapshot), log.json, queue.json, media/*.mp4.
Score = (shares*3 + saved*2 + comments*1.5 + likes*0.5) / views * 1000 ; if completion known: score * (0.5 + completion).
Completion (Instagram) = avg watch time / video length, capped at 1 (approximation from Meta's avg watch).
Posts under 10% of their platform's mean views are dropped (tiny sample). Top 3 / bottom 3 = distinct reels.
Baseline only if < 10 eligible posts or < 7 publishing days in the 14-day window.
Usage: success_repeat.py [YYYY-MM-DD]  -> متابعة/النجاح_يتعاد/<date>.md + .json"""
import csv, json, sys, subprocess, pathlib, datetime as dt
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent.parent
CAIRO = ZoneInfo("Africa/Cairo")
OUT = ROOT / "متابعة" / "النجاح_يتعاد"
WINDOW_D, MIN_AGE_H, MIN_POSTS, MIN_DAYS, LOW_VIEWS = 14, 72, 10, 7, 0.10
MIN_VIEWS = 30  # v3: under this a post is a delivery problem, not a winner (25/12: Facebook r01 = 8 likes / 16 views -> 250 points)
W = {"shares": 3, "saved": 2, "comments": 1.5, "likes": 0.5}


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def duration(video):
    try:
        return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                              "-of", "csv=p=0", str(ROOT / video)], text=True).strip())
    except Exception:
        return None


def score(r):
    v = r["views"]
    if not v: return None
    s = sum(W[k] * (r.get(k) or 0) for k in W) / v * 1000
    if r.get("completion") is not None: s *= 0.5 + r["completion"]
    return round(s, 2)


def collect(now):
    log = json.loads((ROOT / "log.json").read_text("utf-8"))
    q = {i["id"]: i for i in json.loads((ROOT / "queue.json").read_text("utf-8"))}
    ok = [e for e in log if e.get("ok")]
    at = {e["id"]: dt.datetime.fromisoformat(e["at"].rstrip("Z")).replace(tzinfo=dt.timezone.utc) for e in ok}
    meta = {e["id"]: e for e in ok}
    start = now - dt.timedelta(days=WINDOW_D)
    in_win = [e for e in ok if at[e["id"]] >= start]
    rows = []
    if (ROOT / "insights.csv").exists():
        for r in csv.DictReader((ROOT / "insights.csv").open(encoding="utf-8")):
            rows.append({"platform": "instagram", "reel": r["reel"], "views": num(r.get("views_72h")), "reach": num(r.get("reach_72h")),
                         "likes": num(r.get("likes_72h")), "comments": num(r.get("comments_72h")), "saved": num(r.get("saved_72h")),
                         "shares": num(r.get("shares_72h")), "avg_watch_ms": num(r.get("ig_reels_avg_watch_time_72h")),
                         "views_24h": num(r.get("views_24h")), "avg_watch_ms_24h": num(r.get("ig_reels_avg_watch_time_24h")),
                         "likes_24h": num(r.get("likes_24h")), "comments_24h": num(r.get("comments_24h")),
                         "saved_24h": num(r.get("saved_24h")), "shares_24h": num(r.get("shares_24h"))})
    if (ROOT / "stats.csv").exists():
        for r in csv.DictReader((ROOT / "stats.csv").open(encoding="utf-8")):
            rows.append({"platform": r["platform"], "reel": r["reel"], **{k: num(r.get(k)) for k in
                         ("views", "reach", "likes", "comments", "saved", "shares", "avg_watch_ms")}, "error": r.get("error", "")})
    dur = {}
    for r in rows:
        rid = r["reel"]
        if rid not in dur: dur[rid] = duration(q.get(rid, {}).get("video", f"media/{rid}.mp4"))
        r["duration_s"] = dur[rid]
        r["completion"] = (min(1.0, r["avg_watch_ms"] / 1000 / dur[rid]) if r.get("avg_watch_ms") and dur[rid] else None)
        e = meta.get(rid, {})
        r.update(at=e.get("at", ""), slot=e.get("slot", ""), title=q.get(rid, {}).get("title", ""),
                 hook=q.get(rid, {}).get("caption", "").split("\n")[0], variant=q.get(rid, {}).get("variant", "v1"))
        r["age_h"] = round((now - at[rid]).total_seconds() / 3600, 1) if rid in at else None
        r["eligible"] = bool(rid in at and at[rid] >= start and r["age_h"] >= MIN_AGE_H and r["views"])
    return rows, in_win


def rank(rows):
    el = [r for r in rows if r["eligible"]]
    dropped = []
    for plat in {r["platform"] for r in el}:
        p = [r for r in el if r["platform"] == plat]
        mean = sum(r["views"] for r in p) / len(p)
        for r in p:
            if r["views"] < max(LOW_VIEWS * mean, MIN_VIEWS): r["eligible"] = False; dropped.append(r)
    el = [r for r in el if r["eligible"]]
    for r in el: r["score"] = score(r)
    el.sort(key=lambda r: r["score"], reverse=True)
    def distinct(seq, skip=()):
        seen, out = set(skip), []
        for r in seq:
            if r["reel"] not in seen: seen.add(r["reel"]); out.append(r)
            if len(out) == 3: break
        return out
    top = distinct(el); bottom = distinct(reversed(el), {r["reel"] for r in top})
    return el, top, bottom, dropped


def next_real(now, in_win, posts_per_day=1):
    """Estimate (تقدير): first Friday 22:47 Cairo with >=10 posts aged >=72h in the 14-day window and >=7 publishing days,
    assuming one post per day from tomorrow at 21:00 Cairo."""
    times = [dt.datetime.fromisoformat(e["at"].rstrip("Z")).replace(tzinfo=dt.timezone.utc) for e in in_win]
    d = now.astimezone(CAIRO).date()
    for i in range(1, 60):
        day = d + dt.timedelta(days=i)
        times.append(dt.datetime.combine(day, dt.time(21, 5), CAIRO).astimezone(dt.timezone.utc))
        if day.weekday() != 4: continue
        run = dt.datetime.combine(day, dt.time(22, 47), CAIRO).astimezone(dt.timezone.utc)
        win = [t for t in times if run - dt.timedelta(days=WINDOW_D) <= t <= run]
        aged = [t for t in win if (run - t).total_seconds() >= MIN_AGE_H * 3600]
        if len(aged) >= MIN_POSTS and len({t.astimezone(CAIRO).date() for t in win}) >= MIN_DAYS:
            return day.isoformat()
    return None


def pct(x):
    return "—" if x is None else f"{x*100:.0f}%"


def fmt(x, nd=0):
    return "—" if x is None else (f"{x:.{nd}f}" if nd else f"{int(round(x))}")


def main():
    now = dt.datetime.now(dt.timezone.utc)
    if len(sys.argv) > 1: now = dt.datetime.fromisoformat(sys.argv[1]).replace(tzinfo=CAIRO).astimezone(dt.timezone.utc)
    today = now.astimezone(CAIRO).date().isoformat()
    rows, in_win = collect(now)
    el, top, bottom, dropped = rank(rows)
    pub_days = sorted({dt.datetime.fromisoformat(e["at"].rstrip("Z")).replace(tzinfo=dt.timezone.utc).astimezone(CAIRO).date().isoformat() for e in in_win})
    n_el = len({(r["platform"], r["reel"]) for r in el})
    baseline = n_el < MIN_POSTS or len(pub_days) < MIN_DAYS
    nxt = next_real(now, in_win) if baseline else None
    res = {"date": today, "mode": "baseline" if baseline else "ranking", "posts_in_window": len(in_win), "publishing_days": pub_days,
           "eligible_rows": n_el, "next_real_comparison_estimate": nxt, "top": top, "bottom": bottom,
           "dropped_low_views": [(r["platform"], r["reel"]) for r in dropped], "rows": rows}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{today}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str) + "\n", "utf-8")
    L = [f"# النجاح يتعاد — {today}", "",
         f"- الوضع: **{'خط أساس بس' if baseline else 'ترتيب'}** (بوستات في آخر 14 يوم: {len(in_win)}، أيام نشر: {len(pub_days)}، بوستات عمرها ≥72 ساعة وليها أرقام: {n_el}).",
         "- المعادلة: (مشاركة×3 + حفظ×2 + تعليق×1.5 + لايك×0.5) ÷ المشاهدات × 1000، × (0.5 + الإكمال) لو متاح. الإكمال = متوسط المشاهدة ÷ طول الفيديو (تقريبي).",
         "- الحساب: `python3 scripts/success_repeat.py` (الكود في الريبو، والنتيجة الكاملة في ملف .json جنب ده).", ""]
    if baseline and nxt:
        L.append(f"- أول مقارنة حقيقية: **الجمعة {nxt}** (تقدير: لو النشر ماشي بوست كل يوم من بكرة).")
    L += ["", "## كل البوستات", "", "| المنصة | البوست | النشر | العمر (س) | مشاهدات 72س | لايك | تعليق | حفظ | مشاركة | الإكمال | النقاط |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: (r["reel"], r["platform"])):
        L.append(f"| {r['platform']} | {r['reel']} {r['title']} | {r['at'][:16]} ({r['slot']}) | {fmt(r['age_h'])} | {fmt(r['views'])} | {fmt(r['likes'])} | {fmt(r['comments'])} | {fmt(r['saved'])} | {fmt(r['shares'])} | {pct(r['completion'])} | {fmt(r.get('score'), 2) if r.get('score') is not None else '—'} |")
    ig24 = [r for r in rows if r["platform"] == "instagram" and r.get("views_24h")]
    if ig24:
        L += ["", "## مرجع 24 ساعة (إنستجرام، مش للترتيب)", "", "| البوست | مشاهدات 24س | لايك | حفظ | مشاركة | تعليق | متوسط المشاهدة | الطول | الإكمال | نقاط 24س |", "|---|---|---|---|---|---|---|---|---|---|"]
        for r in ig24:
            comp = (min(1, r["avg_watch_ms_24h"] / 1000 / r["duration_s"]) if r.get("avg_watch_ms_24h") and r["duration_s"] else None)
            s24 = score({"views": r["views_24h"], "likes": r["likes_24h"], "comments": r["comments_24h"], "saved": r["saved_24h"],
                         "shares": r["shares_24h"], "completion": comp}) if r.get("likes_24h") is not None else None
            L.append(f"| {r['reel']} | {fmt(r['views_24h'])} | {fmt(r['likes_24h'])} | {fmt(r['saved_24h'])} | {fmt(r['shares_24h'])} | {fmt(r['comments_24h'])} | {fmt(r['avg_watch_ms_24h'] and r['avg_watch_ms_24h']/1000, 1)} ث | {fmt(r['duration_s'], 1)} ث | {pct(comp)} | {fmt(s24, 2) if s24 is not None else '—'} |")
    if not baseline:
        for name, lst in (("أعلى 3", top), ("أوطى 3", bottom)):
            L += ["", f"## {name}", ""] + [f"{i}. {r['reel']} ({r['platform']}) — نقاط {r['score']} — {fmt(r['views'])} مشاهدة" for i, r in enumerate(lst, 1)]
    if dropped:
        L += ["", "اتشالوا من الترتيب (أقل من 10٪ من متوسط مشاهدات منصتهم): " + "، ".join(f"{r['reel']}/{r['platform']}" for r in dropped)]
    errs = sorted({r['platform'] + ': ' + r['error'][:80] for r in rows if r.get('error')})
    if errs: L += ["", "## مصادر ناقصة", ""] + [f"- {e}" for e in errs]
    (OUT / f"{today}.md").write_text("\n".join(L) + "\n", "utf-8")
    print(json.dumps({k: res[k] for k in ("date", "mode", "posts_in_window", "publishing_days", "eligible_rows", "next_real_comparison_estimate")}
                     | {"top": [(r["reel"], r["platform"], r["score"]) for r in top], "bottom": [(r["reel"], r["platform"], r["score"]) for r in bottom]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
