#!/usr/bin/env python3
"""فحص قبل النشر (30/12، «ثبّت قبل ما تكبّر»).
usage: CF_ACCOUNT=.. CF_TOKEN=.. GEMINI_KEY=.. python3 check_prepublish.py EP_DIR [VIDEO]
1) تفريغ صوت الفيديو النهائي (whisper-large-v3-turbo؛ faster-whisper المحلي اتجرب ومحجوب تحميله من HF)
   ومقارنته بـ narration.txt: جملة ناقصة، رقم مختلف، اسم (عمر/أمل/نونو/أي اسم في reel.json names) ناقص.
2) الكروت والترجمة (ov/*.png): النص جوه الكادر بهامش 24px.
3) فريمات من الفيديو لـ Gemini: العربي متصل ومش معكوس ومش متقطع ومش برة الكادر.
الخروج 0 = نجح، 1 = فيه مشكلة (التقرير في EP_DIR/prepublish.json).
"""
import os, sys, re, json, glob, base64, difflib, subprocess, urllib.request, tempfile
D = os.path.abspath(sys.argv[1]); NAME = os.path.basename(D)
V = sys.argv[2] if len(sys.argv) > 2 else f'{D}/{NAME}.mp4'
CFG = json.load(open(f'{D}/reel.json')) if os.path.exists(f'{D}/reel.json') else {}
AR_DIG = str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789')
NUMW = {'واحد':1,'واحده':1,'اتنين':2,'اثنين':2,'تلاته':3,'ثلاثه':3,'اربعه':4,'خمسه':5,'سته':6,'سبعه':7,'تمانيه':8,'ثمانيه':8,'تسعه':9,'عشره':10,'عشرين':20,'تلاتين':30,'خمسين':50,'ميه':100,'مية':100}
def norm(x):
    x = re.sub('[\u064B-\u0652\u0640]', '', x.translate(AR_DIG))
    x = re.sub('[أإآ]', 'ا', x).replace('ى', 'ي').replace('ة', 'ه').replace('ؤ', 'و').replace('ئ', 'ي')
    return re.sub(r'[^\u0621-\u064A0-9 ]', ' ', x)
def words(x): return norm(x).split()
def nums(ws): return sorted([w for w in ws if w.isdigit()] + [str(NUMW[w]) for w in ws if w in NUMW])
def sh(*a): return subprocess.check_output(a, stderr=subprocess.DEVNULL)

rep = {'video': V, 'problems': []}
P = rep['problems']
# 1) الصوت
lines = [l.strip() for l in open(f'{D}/narration.txt', encoding='utf-8') if l.strip()]
tmp = tempfile.mkdtemp()
sh('ffmpeg', '-y', '-i', V, '-ac', '1', '-ar', '16000', '-b:a', '64k', f'{tmp}/a.mp3')
rq = urllib.request.Request(f"https://api.cloudflare.com/client/v4/accounts/{os.environ['CF_ACCOUNT']}/ai/run/@cf/openai/whisper-large-v3-turbo",
    data=json.dumps({'audio': base64.b64encode(open(f'{tmp}/a.mp3', 'rb').read()).decode(), 'language': 'ar'}).encode(),
    headers={'Authorization': f"Bearer {os.environ['CF_TOKEN']}", 'Content-Type': 'application/json', 'User-Agent': 'curl/8'})
res = json.load(urllib.request.urlopen(rq, timeout=180))['result']
heard = res.get('text', ''); rep['heard'] = heard
H = words(heard)
for w in ['اشتركوا', 'اشترك', 'ترجمه', 'نانسي']:
    if w in H and w not in words(' '.join(lines)): P.append(f'كلام زيادة: «{w}»')
names = set(CFG.get('names', [])) | {'عمر', 'امل', 'نونو'}
rep['lines'] = []
for i, l in enumerate(lines):
    S = words(l)
    if not S: continue
    best, bj = 0, 0  # أقرب نافذة في المسموع بنفس الطول ±2
    for L in range(max(1, len(S) - 2), len(S) + 3):
        for j in range(0, max(1, len(H) - L + 1)):
            r = difflib.SequenceMatcher(None, ' '.join(S), ' '.join(H[j:j + L])).ratio()
            if r > best: best, bj, bl = r, j, L
    seg = H[bj:bj + bl] if best else []
    row = {'i': i, 'line': l, 'match': round(best, 2), 'heard': ' '.join(seg)}
    if best < 0.70: P.append(f'سطر {i:02d} ناقص أو مختلف ({best:.2f}): {l}')
    if nums(S) != nums(seg): P.append(f'سطر {i:02d} رقم مختلف: {nums(S)} ≠ {nums(seg)}')
    for nm in names:
        if S.count(norm(nm).strip()) > sum(difflib.SequenceMatcher(None, norm(nm).strip(), h).ratio() >= 0.8 for h in seg):
            P.append(f'سطر {i:02d} الاسم «{nm}» مااتسمعش صح')
    rep['lines'].append(row)
# 2) حدود الكروت
try:
    from PIL import Image
    for f in sorted(glob.glob(f'{D}/ov/*.png')):
        im = Image.open(f)
        if im.mode != 'RGBA': continue
        bb = im.getchannel('A').point(lambda a: 255 if a > 40 else 0).getbbox()
        if bb and (bb[0] < 24 or bb[1] < 24 or bb[2] > im.width - 24 or bb[3] > im.height - 24):
            P.append(f'نص برة الكادر أو لازق في الحافة: ov/{os.path.basename(f)} {bb}')
except ImportError:
    rep['ov_check'] = 'PIL مش موجود'
# 3) فريمات لـ Gemini
if os.environ.get('GEMINI_KEY'):
    dur = float(sh('ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', V))
    parts = []
    ts = [x * dur / 9 + 0.6 for x in range(9)]
    mj = next((j for j in [V + '.json', f'{D}/{NAME}.mp4.json'] if os.path.exists(j)), None)
    if mj:  # فريم في نص كل كارت مؤثر/سؤال (بتظهر 1.4 ث بس فممكن تفلت من العينة)
        J = json.load(open(mj))
        ts += [(a + b) / 2 for a, b, c in J.get('cards', [])] or [a + 0.6 for a, n in J.get('sfx', [])]
    ts = sorted(t for t in ts if t < dur - 0.1)
    for k, t in enumerate(ts):
        sh('ffmpeg', '-y', '-ss', f'{t:.2f}', '-i', V, '-frames:v', '1', '-vf', 'scale=540:-1', '-q:v', '4', f'{tmp}/f{k}.jpg')
        parts.append({'inline_data': {'mime_type': 'image/jpeg', 'data': base64.b64encode(open(f'{tmp}/f{k}.jpg', 'rb').read()).decode()}})
    q = (f'These are {len(ts)} frames of an Egyptian-Arabic kids reel. Check ONLY the Arabic text overlays (captions, title, cards). '
         'Return JSON {"ok":bool,"issues":[{"frame":n,"problem":"..."}]}. Flag: letters disconnected (isolated forms), reversed word or letter order '
         '(left-to-right), text cut off by the frame edge, text hidden behind another element, a face covered by text, garbled/misspelled Arabic. '
         'Do not flag style choices: an intentional line break inside a title, or text placed over the body or background, is fine; only flag text that covers a face.')
    body = {'contents': [{'parts': parts + [{'text': q}]}], 'generationConfig': {'responseMimeType': 'application/json', 'temperature': 0}}
    for m in ['gemini-2.5-flash', 'gemini-2.5-flash-lite']:
        try:
            r = urllib.request.Request(f'https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent', data=json.dumps(body).encode(),
                                       headers={'x-goog-api-key': os.environ['GEMINI_KEY'], 'Content-Type': 'application/json'})
            g = json.loads(json.load(urllib.request.urlopen(r, timeout=180))['candidates'][0]['content']['parts'][0]['text'])
            rep['text_review'] = g; rep['text_review_model'] = m
            # Gemini بيغلط في قراية العربي (30/12: قال «مكانه» معكوسة وهي سليمة) ⇒ تنبيه يتشاف بالعين، مش رفض
            rep['warnings'] = [f"نص في الصورة (فريم {x.get('frame')}، {ts[int(x.get('frame', 1)) - 1] if str(x.get('frame', '')).isdigit() and 0 < int(x.get('frame')) <= len(ts) else '?'} ث): {x.get('problem')}" for x in g.get('issues', [])]
            break
        except Exception as e:
            rep['text_review_error'] = str(e)[:200]
if os.environ.get('GEMINI_KEY'):  # لوحة الفريمات للفحص بالعين
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-pattern_type', 'glob', '-i', f'{tmp}/f*.jpg', '-vf', 'scale=270:-1,tile=6x3', f'{D}/prepublish_frames.jpg'])
json.dump(rep, open(f'{D}/prepublish.json', 'w'), ensure_ascii=False, indent=1)
print(f'{NAME}: {"نجح" if not P else "فيه مشاكل"}')
for p in P: print(' -', p)
for w in rep.get('warnings', []): print(' ! (بالعين)', w)
if rep.get('warnings'): print(' لوحة الفريمات:', f'{D}/prepublish_frames.jpg')
sys.exit(1 if P else 0)
