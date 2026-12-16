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
    sc = [{"id": f"s{i+1:02d}", "chars": c.split(), "action": a + ", framed from the knees up, no text anywhere"} for i, (c, a) in enumerate(e["scenes"])]
    assert len(sc) == len(lines), "لازم مشهد لكل سطر"
    json.dump({"out": f"{D}/scenes", "size": [768, 1360], "chars": chars, "scenes": sc}, open(f"{D}/spec.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    r = json.load(open(f"{BASE}/تسويق/ريل_1/reel.json", encoding="utf-8"))
    n = len(lines)
    r.update(hook=e["hook_text"], scenes=n, cta_spoken=[n, n + 1], tempo=1.1, page_flip=False, end=END,
             sfx=[[s["at"], SFX.get(s["name"], s["name"]), 0.4, 0.3, s["card"]] for s in e.get("sfx", [])])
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


def render(e, D):
    out = f"{D}/{e['id']}.mp4"
    subprocess.run([sys.executable, f"{HERE}/make_episode.py", D, out], check=True, cwd="/tmp")
    subprocess.run([sys.executable, f"{CODE}/make_cover.py", f"{D}/final/s01.jpg", e["hook_text"], f"{D}/غلاف.jpg", f"عمر وأمل · {e['title']}"], check=True, cwd="/tmp")
    return out


if __name__ == "__main__":
    e = [x for x in json.load(open(sys.argv[1], encoding="utf-8")) if x["id"] == sys.argv[2]][0]
    step = sys.argv[3] if len(sys.argv) > 3 else "all"; D = f"{BASE}/v2/حلقات/{e['id']}"; os.makedirs(D, exist_ok=True)
    if step in ("prep", "all"): prep(e, D)
    if step in ("images", "all"): images(D, len(e["lines"]))
    if step in ("tts", "all"): tts(D)
    if step in ("render", "all"): print(render(e, D))
