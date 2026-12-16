#!/usr/bin/env python3
"""مكتبة مؤثرات v2 متولّدة بالكود (ملكنا 100٪، من غير رخص) — مؤثرات كرتون معروفة، من غير موسيقى أو آلات أو لحن.
كل مؤثر له اسم كارت بيظهر على الشاشة، ونوع المشهد اللي يتحط فيه. ممنوع: صرصار، «لمعة»، صراخ/شهقة.
usage: sfx_lib.py OUT_DIR   → OUT_DIR/<id>.wav + OUT_DIR/عينة_المؤثرات.wav (بالترتيب، بينهم ثانية سكوت)"""
import numpy as np, wave, sys, os, json
SR = 48000
LIB = {  # id: (اسم الكارت, يتحط فين)
    "whoosh": ("💨 فِيييو", "حركة سريعة، حد بيجري أو بيخرج، انتقال مفاجئ"),
    "boing": ("🌀 بوينج", "نطّة، رفض عنيد، حاجة بتترد"),
    "scratch": ("⏹️ إيه ده؟!", "مفاجأة أو كلام غريب (زي «نرجّعه المستشفى؟»)، وقفة كوميدية"),
    "pop": ("💡 بوب", "فكرة جت، حد ظهر فجأة، نونو نوّرت"),
    "bonk": ("🤕 طاخ", "خبطة خفيفة، حاجة وقعت، «فشلت الخطة»"),
    "zip": ("⚡ زِب", "حد استخبى بسرعة، لبس بسرعة، قفل شنطة"),
}


def env(n, a=0.005, r=0.2):
    t = np.arange(n) / SR; e = np.minimum(1, t / a) * np.exp(-t / r); return e


def noise(n, seed=1): return np.random.default_rng(seed).standard_normal(n)


def bandsweep(x, f0, f1, q=6):
    """فلتر band-pass بيتحرك (state-variable) من f0 لـ f1."""
    y = np.zeros_like(x); low = band = 0.0; f = np.geomspace(f0, f1, len(x))
    for i, v in enumerate(x):
        k = 2 * np.sin(np.pi * f[i] / SR); high = v - low - band / q; band += k * high; low += k * band; y[i] = band
    return y


def make(id_):
    if id_ == "whoosh":
        n = int(0.45 * SR); x = bandsweep(noise(n), 250, 3500, 3); t = np.linspace(0, 1, n); return x * np.sin(np.pi * t) ** 1.5
    if id_ == "boing":
        n = int(0.7 * SR); t = np.arange(n) / SR; f = 140 * (1 + 0.9 * t) + 40 * np.exp(-4 * t) * np.sin(2 * np.pi * 11 * t)
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.003, 0.28)
    if id_ == "scratch":
        n = int(0.55 * SR); t = np.arange(n) / SR; sp = 1 + 0.9 * np.sin(2 * np.pi * 5.5 * t)  # قدّام وورا
        x = bandsweep(noise(n, 3), 600, 600, 2.5) * 0.6 + np.sin(2 * np.pi * np.cumsum(300 * sp) / SR) * 0.5
        return x * np.minimum(1, t / 0.01) * np.clip((0.55 - t) / 0.08, 0, 1)
    if id_ == "pop":
        n = int(0.12 * SR); t = np.arange(n) / SR; f = 900 * np.exp(-18 * t) + 180
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.001, 0.035)
    if id_ == "bonk":
        n = int(0.3 * SR); t = np.arange(n) / SR; f = 420 * np.exp(-6 * t) + 160
        return (np.sin(2 * np.pi * np.cumsum(f) / SR) + 0.25 * bandsweep(noise(n, 5), 1800, 900, 2) * np.exp(-t / 0.02)) * env(n, 0.001, 0.08)
    if id_ == "zip":
        n = int(0.22 * SR); x = bandsweep(noise(n, 7), 1500, 7000, 4); t = np.linspace(0, 1, n); return x * t ** 0.5 * np.clip((1 - t) / 0.1, 0, 1)


def save(p, x, peak=0.7):
    x = x / (np.max(np.abs(x)) + 1e-9) * peak; s = np.repeat(x[:, None], 2, 1)
    with wave.open(p, "wb") as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((s * 32767).astype(np.int16).tobytes())


if __name__ == "__main__":
    out = sys.argv[1]; os.makedirs(out, exist_ok=True); allx = []
    for k in LIB:
        x = make(k); save(f"{out}/{k}.wav", x); allx += [x / np.max(np.abs(x)) * 0.7, np.zeros(SR)]
    save(f"{out}/عينة_المؤثرات.wav", np.concatenate(allx))
    json.dump({k: {"card": c, "use": u} for k, (c, u) in LIB.items()}, open(f"{out}/المكتبة.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("ok", list(LIB))
