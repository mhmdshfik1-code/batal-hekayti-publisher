#!/usr/bin/env python3
"""مراجع v2 المستقل: checklist بدرجات (من 10) + حكم Gemini اختياري بمعايير مكتوبة.
الكاتب (Claude) مش هو المراجع: القواعد هنا ثابتة بالكود، والحكم التاني من موديل مختلف (Gemini) ببرومبت المراجع.
usage: score.py episode.json [--judge] [--log] | score.py audit   → يطبع JSON بالدرجات وسبب كل خصم. الحد الأدنى للنشر 8.5.
"""
import json, re, sys, os, urllib.request

MIN_SCORE = 8.5
WPS = 1.53  # كلمة/ثانية للفيديو كله (هوك+كارت نهاية) — متعايرة بالكود من ريلز v1: 197 كلمة في 128.98 ث
BANNED = {
    "موسيقى/غُنا": r"موسيق|أغني|اغني|غنّ|غنى |غنت|طبل|إيقاع|ايقاع|لحن|نشيد|أنشود",
    "نص ديني": r"(^|\s)(آية|آيات)|سورة|حديث شريف|قرآن|مصحف",
    "سحر/جن": r"سحر|ساحر|جن |جنّ|عفريت|تعويذ",
    "مؤثر ممنوع": r"لمعة|صرصار",
    "سياسة": r"رئيس|حكومة|انتخاب|سياس",
    "علامات تجارية": r"ديزني|باربي|سبايدر|ماكدونالدز|كوكاكولا|بيبسي|آيفون|ايفون|نايك|أديداس|يوتيوبر",
    "سعر جوه الحلقة": r"\d+ ?(ج|جنيه|د\.ك)|خصم",
}
# v3 (24/12/2026): طلب كومنت بكلمة = comment baiting عند Meta (facebook.com/business/help/259911614709806) ⇒ ممنوع
BANNED["طلب كومنت بكلمة (Meta بتقلل توزيعه)"] = r"(اكتب|اكتبي|اكتبوا|اكتبولنا|علّق|علقوا)[^.\n]{0,25}(كلمة|كومنت|تعليق|حرف|رقم|إيموجي)|منشن|اعمل(وا)? (لايك|شير)"
ASKS = {"متابعة": r"تابع(نا|ونا|وا|ي)?(?=\W|$)", "رسايل/طلب": r"ابعتلنا|ابعتولنا|اطلب|في الرسايل", "حفظ": r"احفظ", "مشاركة": r"شارك|ابعت(ها|يها|وها) ل", "هدية/لينك": r"حمّل|حمل الهدية|اللينك في"}
ASK_BEFORE_S = 6.0  # وسيط ثواني المشاهدة 24/12: 6.0 ث، والطلب القديم كان بييجي عند ث 35.6 ⇒ 0 من 11 ريل وصلوله
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REVIEWS = os.path.join(ROOT, "v3", "data", "reviews.jsonl")
OPEN_END = r"…$|\.\.\.$|؟$|الحلقة الجاية|بكرة|يا ترى|نكمل"
PARENTS = r"ماما|بابا|تيتا|جدو|خالتو|عمو"


def words(t): return len(re.findall(r"\S+", t))


def norm(t): return re.sub(r"[^\w\s]|[\u064b-\u0652]", "", t.replace("<br>", " ")).split()


def sameness(ep, prev):
    """سياسة يوتيوب (المحتوى المتكرر): مقارنة بآخر 5 فيديوهات. بيرجّع سبب الرفض أو None."""
    import difflib
    a = norm(ep["lines"][0]["text"])
    for p in prev[-5:]:
        b = norm(p["first_line"])
        if difflib.SequenceMatcher(None, a, b).ratio() >= 0.6: return f"افتتاح شبه {p['id']}: «{p['first_line']}»"
    t = ep.get("template")
    if t and len(prev) >= 4 and all(p.get("template") == t for p in prev[-4:]): return f"نفس القالب «{t}» خامس مرة ورا بعض"
    return None


def load_prev(exclude):
    """آخر الفيديوهات بترتيب الطابور من v3/data/transcripts.json."""
    try:
        tx = json.load(open(os.path.join(ROOT, "v3/data/transcripts.json"), encoding="utf-8"))
        q = sorted(json.load(open(os.path.join(ROOT, "queue.json"), encoding="utf-8")), key=lambda i: i["date"])
    except FileNotFoundError: return []
    return [{"id": i["id"], "first_line": tx[i["id"]]["lines"][0]["text"], "template": i.get("template", "v1" if i["id"].startswith("r") else None)}
            for i in q if i["id"] in tx and i["id"] not in exclude]


def audit():
    """لو رفض 0 من آخر 20 يبقى مش بيراجع."""
    r = [json.loads(l) for l in open(REVIEWS, encoding="utf-8")][-20:]
    rej = sum(not x["pass"] for x in r)
    return {"reviews": len(r), "rejected": rej, "verdict": "لسه أقل من 20 مراجعة" if len(r) < 20 else ("شدّد المعايير: رفض 0 من 20" if rej == 0 else "بيراجع فعلاً")}


def score(ep, prev=()):
    lines = [l["text"] for l in ep["lines"]]
    body = " ".join(lines)
    allt = body + " " + ep.get("caption", "") + " " + ep.get("hook_text", "")
    res, fails = [], []
    ht = ep.get("hook_test")  # «ثبّت قبل ما تكبّر» 30/12→13/1: أول ثانيتين + 25–30 ث

    def item(name, pts, ok, why=""):
        res.append({"item": name, "max": pts, "got": pts if ok else 0, **({} if ok else {"why": why})})

    for k, rx in BANNED.items():
        m = re.search(rx, (body + " " + ep.get("hook_text", "")) if k == "سعر جوه الحلقة" else allt)
        if m: fails.append(f"{k}: «{m.group(0)}»")
    v3 = "ask" in ep  # حلقات v3 عندها ask {text, at_s}: طلب واحد بس وبدري. حلقات قبل كده بتتقيّم زي ما كانت
    if v3:
        ask_txt = " ".join([ep["ask"]["text"], ep.get("cta", ""), ep.get("caption", "").split("#")[0]])
        kinds = [k for k, rx in ASKS.items() if re.search(rx, ask_txt)]
        if len(kinds) != 1: fails.append(f"لازم طلب واحد بس، لقيت {len(kinds)}: {kinds}")
        if ep["ask"]["at_s"] >= ASK_BEFORE_S: fails.append(f"الطلب عند ث {ep['ask']['at_s']} (لازم قبل {ASK_BEFORE_S})")
        if ht:
            if words(ep["lines"][0]["text"]) > 7: fails.append("أول سطر أطول من 7 كلمات (لازم يخلص قبل ≈3.5 ث)")
            if re.match(r"(كان |مرة |في يوم|النهارده |أهلا|إزيكم)", ep["lines"][0]["text"]): fails.append("تمهيد قبل الحدث")
            sh = (ep.get("shots") or [[]])[0]
            if len(sh) < 2 or sh[0][2] * (ep.get("first_line_s") or 3.3) > 2.1: fails.append("مافيش قطعة صورة في أول ثانيتين")
        w = sameness(ep, list(prev))
        if w: fails.append(w)
    dur = ep.get("duration_s") or round(words(body + " " + ep.get("cta", "")) / WPS, 1)
    lo = 25 if ht else 20
    item(f"الطول {lo}–30 ث", 1.5, lo <= dur <= 30, f"{dur} ث")
    first = lines[0] if lines else ""
    hook_ok = words(first) <= 9 and re.search(r"[!؟?]|مش |لأ|ليه", first) and words(ep.get("hook_text", "").replace("<br>", " ")) <= 5
    item("هوك: أول سطر ≤ 9 كلمات فيه صراع + نص الشاشة ≤ 5 كلمات", 1.5, bool(hook_ok), first)
    item("الشخصيات الثابتة (عمر وأمل) بالاسم", 1.0, "عمر" in body and "أمل" in body)
    item("نهاية مفتوحة (آخر سطر قبل الدعوة)", 1.0, bool(re.search(OPEN_END, lines[-1].strip())) if lines else False, lines[-1] if lines else "")
    item("موقف أهل حقيقي (ماما/بابا…)", 1.0, bool(re.search(PARENTS, body)))
    item("إيقاع: 4–7 سطور وكل سطر ≤ 14 كلمة", 0.5, 4 <= len(lines) <= 7 and all(words(l) <= 14 for l in lines))
    cap = ep.get("caption", "")
    cap_body = cap.split("#")[0].strip()
    tags = re.findall(r"#\S+", cap)
    cap_ok = (len(cap_body) <= 220 and len(cap_body.splitlines()[0]) <= 80 and "؟" in cap_body
              and len(tags) <= 5 and "#صنع_بالذكاء_الاصطناعي" in tags)
    item("كابشن: ≤ 220 حرف، أول سطر ≤ 80، سؤال للتعليقات، ≤ 5 هاشتاج منهم #صنع_بالذكاء_الاصطناعي", 1.5, cap_ok,
         f"{len(cap_body)} حرف، {len(tags)} هاشتاج")
    sfx = ep.get("sfx", [])
    item("كل مؤثر عليه كارت باسمه", 1.0, all(s.get("card") for s in sfx))
    cta = ep.get("cta", "")
    item("دعوة واحدة قصيرة مش كتالوج", 1.0, 0 < words(cta) <= 9)
    rules = round(sum(r["got"] for r in res), 2)
    out = {"id": ep.get("id"), "rules_score": rules, "items": res, "duration_s": dur, "hard_fail": fails}
    final = 0 if fails else rules
    if "--judge" in sys.argv:
        j = judge(ep)
        out["judge"] = j
        if j.get("score") is not None and not fails:
            final = round(0.6 * rules + 0.4 * float(j["score"]), 2)
    out["final"] = final
    out["pass"] = final >= MIN_SCORE
    return out


JUDGE_PROMPT = """أنت مراجع محتوى مستقل لريلز إنستجرام مصرية للأهل (كوميديا تربية نضيفة، شخصيات ثابتة: عمر 6 سنين وأمل 7 سنين ونونو اليراعة).
قيّم الحلقة دي من 10 على: (1) الهوك بيوقف الإصبع في أول ثانيتين (2) الموقف مصري وحقيقي الأهل يقولوا «ده ابني بالظبط»
(3) فيه ضحكة/مفارقة واضحة (4) النهاية المفتوحة بتخلي حد يتابع (5) نضيف تماماً ومن غير موسيقى أو دين أو سحر أو ماركات.
رجّع JSON بس: {"score": رقم, "weakest": "أضعف نقطة في جملة", "fix": "تعديل واحد محدد"}"""


def judge(ep):
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GEMINI_KEY")
    if not key: return {"score": None, "note": "مش متاح (مفيش GEMINI_API_KEY)"}
    txt = JUDGE_PROMPT + "\n\n" + json.dumps({k: ep.get(k) for k in ("hook_text", "lines", "cta", "caption")}, ensure_ascii=False)
    for model in ("gemini-2.5-flash", "gemini-2.5-flash-lite"):
        try:
            req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}",
                data=json.dumps({"contents": [{"parts": [{"text": txt}]}], "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}).encode(),
                headers={"Content-Type": "application/json"})
            r = json.load(urllib.request.urlopen(req, timeout=60))
            d = json.loads(r["candidates"][0]["content"]["parts"][0]["text"])
            d["model"] = model; return d
        except Exception as e:
            err = str(e)[:200]
    return {"score": None, "note": f"فشل: {err}"}


def calibrate(pairs):
    """pairs = [(عدد الكلمات, الثواني الفعلية)] → كلمة/ثانية."""
    return round(sum(w for w, _ in pairs) / sum(s for _, s in pairs), 2)


if __name__ == "__main__":
    if sys.argv[1] == "audit": print(json.dumps(audit(), ensure_ascii=False)); sys.exit()
    eps = json.load(open(sys.argv[1], encoding="utf-8"))
    eps = eps if isinstance(eps, list) else [eps]
    prev, res = load_prev({e["id"] for e in eps}), []
    for e in eps:
        res.append(score(e, prev)); prev.append({"id": e["id"], "first_line": e["lines"][0]["text"], "template": e.get("template")})
    if "--log" in sys.argv:
        import datetime
        with open(REVIEWS, "a", encoding="utf-8") as f:
            for r in res: f.write(json.dumps({"date": datetime.date.today().isoformat(), "id": r["id"], "final": r["final"], "pass": r["pass"], "why": r["hard_fail"]}, ensure_ascii=False) + "\n")
    print(json.dumps(res, ensure_ascii=False, indent=1))
