#!/usr/bin/env python3
"""يبني حلقة v2 من pilot JSON: prep → images (CF klein + مراجع Gemini) → tts (Sulafat، TTS_CH=2) → render (make_episode) → cover.
usage: build_episode.py EPISODES.json EP_ID [prep|images|tts|render|all]
البيئة: CF_ACCOUNT CF_TOKEN GEMINI_API_KEY (متغيرات بس). الشغل كله في /mnt/project-files/بطل_حكايتي/v2/حلقات/EP_ID."""
import json, os, sys, subprocess, shutil, glob
BASE = "/mnt/project-files/بطل_حكايتي"; CODE = f"{BASE}/استوديو/الكود"; HERE = os.path.dirname(os.path.abspath(__file__))
V2SFX = "/mnt/project-files/بطل_حكايتي/v2/sfx"  # مكتبة v2 (sfx_lib.py). الشهقة والهتاف اتشالوا 16/12 بطلب محمد
SFX = {k: f"{V2SFX}/{k}.wav" for k in ("whoosh", "boing", "scratch", "pop", "bonk", "zip")}
END = {"h": "حكاية باسم طفلك؟", "sub": "عمر وأمل بيستنوه<br>في حكايته هو", "btn": "ابعتلنا في الرسايل", "off": "",
       "small": "@batal.hekayti · الرسم والراوية بالذكاء الاصطناعي · من غير موسيقى"}


def prep(e, D):
    os.makedirs(f"{D}/final", exist_ok=True)
    cta = e["cta"].split("؟", 1); cta = [cta[0] + "؟", cta[1].strip()] if len(cta) == 2 else [e["cta"], ""]
    lines = [l["text"] for l in e["lines"]]
    open(f"{D}/narration.txt", "w", encoding="utf-8").write("\n".join(lines + cta) + "\n")
    chars = json.load(open(f"{BASE}/تسويق/ريل_1/spec.json", encoding="utf-8"))["chars"]; chars.pop("hero", None)
    refs = f"{CODE}/صور"  # الوصف المعتمد بعد 23/12 (أمل بجزمة) بيغلب وصف ريل_1 القديم اللي كان بيطلّعها حافية
    for k, v in json.load(open(f"{refs}/مراجع_الشخصيات/الوصف.json", encoding="utf-8")).items():
        chars.setdefault(k, {}).update(label=v["label"], desc=v["desc"], ref=f"{refs}/{v['ref']}")
    sc = [{"id": f"s{i+1:02d}", "chars": c.split(), "action": a + ("" if "close-up" in a else ", framed from the knees up") + ", no text anywhere"} for i, (c, a) in enumerate(e["scenes"])]
    if e.get("shots"): assert len(e["shots"]) == len(lines), "لازم لقطات لكل سطر"
    else: assert len(sc) == len(lines), "لازم مشهد لكل سطر"
    json.dump({"out": f"{D}/scenes", "size": [768, 1360], "chars": chars, "scenes": sc}, open(f"{D}/spec.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    r = json.load(open(f"{BASE}/تسويق/ريل_1/reel.json", encoding="utf-8"))
    n = len(lines)
    end = dict(END, **e.get("end", {}))
    if e.get("ask"): r["ask"] = e["ask"]
    for k in ("hook_top", "sfx_top", "hook_secs", "hook_pill", "shots", "focus", "captions"):  # shots = لقطات كل سطر (full/split)، captions=short = سطر واحد قصير
        if e.get(k): r[k] = e[k]
    r.update(hook=e["hook_text"], scenes=n, cta_spoken=[n, n + 1], tempo=e.get("tempo", 1.1), page_flip=False, end=end,
             sfx=[[s["at"], SFX.get(s["name"], s["name"]), 0.4, s.get("off", 0.3), s["card"]] for s in e.get("sfx", [])])
    json.dump(r, open(f"{D}/reel.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    open(f"{D}/caption.txt", "w", encoding="utf-8").write(e["caption"])


def images(D, n):
    subprocess.run([sys.executable, f"{CODE}/صور/gen_images.py", f"{D}/spec.json"], check=True)
    miss = []
    for i in range(1, n + 1):
        p = f"{D}/scenes/s{i:02d}.jpg"
        if not os.path.exists(p):
            miss.append(i); tries = sorted(glob.glob(f"{D}/scenes/s{i:02d}_t*.jpg"))
            if tries: shutil.copy(tries[-1], p)
        if os.path.exists(p): shutil.copy(p, f"{D}/final/s{i:02d}.jpg")
    print("MANUAL_REVIEW:", miss)


def tts(D):
    for f in glob.glob(f"{D}/c*.wav*"): os.remove(f)
    env = dict(os.environ, GEMINI_KEY=os.environ.get("GEMINI_KEY") or os.environ["GEMINI_API_KEY"], TTS_CH=os.environ.get("TTS_CH", "2"))
    subprocess.run([sys.executable, f"{CODE}/tts_story.py", D, "gemini-2.5-flash-preview-tts"], check=True, env=env)
    bad = [f for f in glob.glob(f"{D}/c*.words.json") if "اشترك" in open(f, encoding="utf-8").read()]
    if bad: sys.exit(f"هلوسة «اشتركوا» في {bad} ⇒ أعد tts")


def tight(D, keep=0.35):
    """أي سكتة جوه السطر أطول من 0.45 ث بتتقصّر لـ keep (27/12: الموديل ساب 4.2 ث سكوت في نص سطر)."""
    import wave, numpy as np
    for f in sorted(glob.glob(f"{D}/lines/*.wav")):
        with wave.open(f) as w: pr = w.getparams(); x = np.frombuffer(w.readframes(pr.nframes), np.int16)
        fr = pr.framerate // 100; n = len(x) // fr
        if pr.nchannels != 1 or n < 50: continue
        e = np.sqrt((x[:n * fr].reshape(n, fr).astype(np.float32) ** 2).mean(1)); q = e < 0.025 * np.percentile(e, 95) + 20
        out = []; last = 0; i = 0
        while i < n:
            if not q[i]: i += 1; continue
            j = i
            while j < n and q[j]: j += 1
            if i > 0 and j < n and j - i > 45:
                h = int(keep * 50); out.append(x[last * fr:(i + h) * fr]); last = j - h
            i = j
        if last:
            out.append(x[last * fr:]); y = np.concatenate(out)
            with wave.open(f, "wb") as w: w.setparams(pr); w.writeframes(y.tobytes())
            print("سكتة اتقصّرت", os.path.basename(f), round(len(x) / pr.framerate, 2), "→", round(len(y) / pr.framerate, 2))


def render(e, D):
    tight(D)
    out = f"{D}/{e['id']}.mp4"
    subprocess.run([sys.executable, f"{HERE}/make_episode.py", D, out], check=True, cwd="/tmp")
    subprocess.run([sys.executable, f"{CODE}/make_cover.py", f"{D}/final/s{e.get('cover_scene', 1):02d}.jpg", e.get("cover_words", e["hook_text"]), f"{D}/غلاف.jpg", f"عمر وأمل · {e['title']}"], check=True, cwd="/tmp")
    return out


if __name__ == "__main__":
    e = [x for x in json.load(open(sys.argv[1], encoding="utf-8")) if x["id"] == sys.argv[2]][0]
    step = sys.argv[3] if len(sys.argv) > 3 else "all"; D = f"{BASE}/v2/حلقات/{e['id']}"; os.makedirs(D, exist_ok=True)
    if step in ("prep", "all"): prep(e, D)
    if step in ("images", "all"): images(D, len(e["scenes"]))
    if step in ("tts", "all"): tts(D)
    if step in ("render", "all"): print(render(e, D))
