#!/usr/bin/env python3
"""جرد الفريق بالأرقام — كل رقم من ملفات حقيقية. اللي مش موجود = «مش متاح»."""
import json, glob, csv, os, sys, statistics as st
B = "/mnt/project-files/بطل_حكايتي"
PUB = sys.argv[1] if len(sys.argv) > 1 else "/home/user/batal-hekayti-publisher"
out = {}
# رسام + مراجع الصور
rv = []
for f in glob.glob(f"{B}/تسويق/ريل_*/scenes*/review_log.json"):
    rv += json.load(open(f))
tries = [r["tries"] for r in rv]
out["image"] = {"scenes": len(rv), "pass": sum(r["status"] == "PASS" for r in rv),
    "first_try_pass_pct": round(100 * sum(r["status"] == "PASS" and r["tries"] == 1 for r in rv) / len(rv), 1) if rv else "مش متاح",
    "avg_tries": round(st.mean(tries), 2) if tries else "مش متاح", "max_tries": max(tries) if tries else "مش متاح",
    "reviewer_models": sorted({l[2] for r in rv for l in r["log"]})}
# الراوية
tl = []
for f in glob.glob(f"{B}/تسويق/ريل_*/tts_report.json"):
    tl.append(json.load(open(f)))
lines = sum(len(t["lines"]) for t in tl); sus = sum(len(t["suspicious"]) for t in tl)
out["voice"] = {"reels": len(tl), "lines": lines, "suspicious_lines": sus,
    "suspicious_pct": round(100 * sus / lines, 1) if lines else "مش متاح", "models": sorted({m for t in tl for m in t["models"]})}
# الناشر
log = json.load(open(f"{PUB}/log.json")); q = json.load(open(f"{PUB}/queue.json"))
att = len(log); ok = sum(bool(e.get("ok")) for e in log)
out["publisher"] = {"attempts": att, "ok": ok, "fail_pct": round(100 * (att - ok) / att, 1) if att else "مش متاح",
    "on_time_counted": sum(bool(e.get("counted")) and e.get("ok") for e in log),
    "late_min": [e.get("late_min") for e in log if e.get("ok")],
    "queue_ready": sum(i["status"] == "queued" for i in q), "queue_needs_video": sum(i["status"] == "needs_video" for i in q)}
# المحلل
ins = list(csv.DictReader(open(f"{PUB}/insights.csv")))
v24 = [int(r["views_24h"]) for r in ins if r["views_24h"]]
out["analyst"] = {"reels_measured_24h": len(v24), "reels_published": ok, "views_24h": v24,
    "follows_tracked": os.path.exists(f"{PUB}/account.csv"), "dms_tracked": "مش متاح", "orders": 0}
print(json.dumps(out, ensure_ascii=False, indent=1))
