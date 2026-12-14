#!/usr/bin/env python3
"""تجربة A/B بين v1 وv2 — 20٪ من خانات النشر لمدة 14 يوم.
  ab.py plan START_DATE          → أيام v2 (يوم 2 و6 و10 من 14 = 3 خانات ≈ 21٪)
  ab.py compare [publisher_dir]  → مقارنة بالكود من log.json + insights.csv + account.csv
قاعدة القرار (مكتوبة قبل التجربة): v2 يكسب لو عنده ≥ 3 بوستات محسوبة، ووسيط views_72h أعلى بـ 30٪+،
ومعدل (حفظ+مشاركة)/reach مش أقل من v1. غير كده: v1 يفضل. النتيجة «مؤشر» (عينة صغيرة)، والاستبدال بكارت من محمد.
"""
import csv, json, sys, datetime as dt, statistics as st, pathlib

DAYS, SHARE = 14, 0.2


def plan(start):
    d0 = dt.date.fromisoformat(start)
    k = round(DAYS * SHARE)  # 3
    idx = [2 + i * (DAYS // k) for i in range(k)]  # 2, 6, 10 → متفرقة بين الخانتين 13:00/21:00
    return [(d0 + dt.timedelta(days=i)).isoformat() for i in idx]


def num(x):
    try: return float(x)
    except (TypeError, ValueError): return None


def compare(pub):
    pub = pathlib.Path(pub)
    log = json.load(open(pub / "log.json"))
    q = {i["id"]: i for i in json.load(open(pub / "queue.json"))}
    ins = {r["media_id"]: r for r in csv.DictReader(open(pub / "insights.csv", encoding="utf-8"))}
    acc = list(csv.DictReader(open(pub / "account.csv", encoding="utf-8"))) if (pub / "account.csv").exists() else []
    foll = {r["date"]: num(r["followers"]) for r in acc}
    rows = []
    for e in log:
        if not e.get("ok"): continue
        r = ins.get(e["media_id"], {})
        v = q.get(e["id"], {}).get("variant", "v1")
        reach = num(r.get("reach_72h")) or num(r.get("reach_24h"))
        ss = [num(r.get(f"{k}_72h")) for k in ("saved", "shares")]
        nd = (dt.date.fromisoformat(e["date"]) + dt.timedelta(days=1)).isoformat()
        rows.append({"id": e["id"], "variant": v, "views_24h": num(r.get("views_24h")), "views_72h": num(r.get("views_72h")),
                     "save_share_rate": (sum(ss) / reach) if reach and None not in ss else None,
                     "avg_watch_ms": num(r.get("ig_reels_avg_watch_time_72h")),
                     "new_followers": (foll[nd] - foll[e["date"]]) if foll.get(nd) is not None and foll.get(e["date"]) is not None else None})
    out = {}
    for v in ("v1", "v2"):
        g = [r for r in rows if r["variant"] == v]
        med = lambda k: (st.median([r[k] for r in g if r[k] is not None]) if any(r[k] is not None for r in g) else "مش متاح")
        out[v] = {"n": len(g), **{k: med(k) for k in ("views_24h", "views_72h", "save_share_rate", "avg_watch_ms", "new_followers")},
                  "dms": "مش متاح (يتعد يدوي لحد ربط الرسايل)", "orders": "من سجل الطلبات"}
    a, b = out["v1"], out["v2"]
    wins = (b["n"] >= 3 and isinstance(a["views_72h"], float) and isinstance(b["views_72h"], float)
            and b["views_72h"] >= 1.3 * a["views_72h"]
            and (not isinstance(a["save_share_rate"], float) or (isinstance(b["save_share_rate"], float) and b["save_share_rate"] >= a["save_share_rate"])))
    out["verdict"] = "v2 كسب (مؤشر) — محتاج كارت موافقة من محمد" if wins else "v1 يفضل / البيانات مش كفاية"
    return out


if __name__ == "__main__":
    if sys.argv[1] == "plan": print(json.dumps(plan(sys.argv[2])))
    else: print(json.dumps(compare(sys.argv[2] if len(sys.argv) > 2 else "."), ensure_ascii=False, indent=1))
