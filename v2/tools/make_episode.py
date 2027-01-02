"""v2 (نسخة من make_reel.py بتاع v1 من غير ما نلمسه) + كارت باسم كل مؤثر + كارت نهاية من غير سعر.
ريل عمودي 1080×1920 (إنستجرام/تيك توك/شورتس) — بطل حكايتي (2026-12-12).
الفولدر: narration.txt (سطر لكل مشهد، وآخر سطرين للدعوة)، lines/NN.wav، final/sNN.jpg، reel.json (hook, cta, sfx).
نفس الاستوديو: rembg + parallax وزووم، ترجمة Cairo كلمة بكلمة، إفصاح AI ثابت، مؤثرات معتمدة بس، من غير موسيقى.
usage: python3 make_reel.py REEL_DIR OUT.mp4"""
import sys,os,re,json,subprocess,numpy as np,cv2,shutil
HERE='/mnt/project-files/بطل_حكايتي/استوديو/الكود'; D=sys.argv[1]; OUT=sys.argv[2]
CFG=json.load(open(f'{D}/reel.json',encoding='utf-8'))
W,H,FPS=1080,1920,30; TEMPO=CFG.get('tempo',1.0)
L=open(f'{D}/narration.txt',encoding='utf-8').read().strip().split('\n'); NS=CFG['scenes']   # عدد المشاهد
dur=lambda p: float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',p]))
os.makedirs(f'{D}/lines_fast',exist_ok=True)
def declick(src,dst):
    """Gemini TTS ساعات بيطلّع سبايك عينة واحدة (بيتسمع تكتكة). بنلاقيه ونستبدل حواليه بخط مستقيم."""
    import wave
    with wave.open(src) as f: pr=f.getparams(); x=np.frombuffer(f.readframes(pr.nframes),np.int16).astype(np.float32)
    d=np.abs(np.diff(x)); env=np.convolve(np.abs(x),np.ones(240)/240,'same'); bad=np.where(d>0.25*32768)[0]; n=0
    for b in bad:
        a0,a1=max(0,b-24),min(len(x)-1,b+24)
        if np.abs(x[a0:a1]).max()>4*max(env[b],300): x[a0:a1+1]=np.linspace(x[a0],x[a1],a1-a0+1); n+=1
    with wave.open(dst,'wb') as f: f.setparams(pr); f.writeframes(np.clip(x,-32768,32767).astype(np.int16).tobytes())
    return n
for i in range(len(L)):
    subprocess.run(['ffmpeg','-v','error','-y','-i',f'{D}/lines/{i:02d}.wav','-af',f'lowpass=f=7500,lowpass=f=7500,lowpass=f=7500,deesser=i=0.6,atempo={TEMPO},afade=t=in:d=0.03,areverse,afade=t=in:d=0.06,areverse',f'{D}/lines_fast/{i:02d}.wav'],check=True)
d=[dur(f'{D}/lines_fast/{i:02d}.wav') for i in range(len(L))]
# ---- التايم لاين
t=0.0; SEG=[]; CAP=[]; VO=[]
SHOTS=CFG.get('shots')  # 29/12: لقطات جوه السطر [["full",1,0.6],["split",[1,2],0.4]] بقطع مباشر، بدل مشهد واحد لكل سطر
for i in range(NS):
    a=t; t+=0.2 if i==0 else 0.3; VO.append((t,i)); CAP.append((t,t+d[i]+0.1,L[i])); t+=d[i]+0.15
    if SHOTS:
        q=a
        for kind,im,fr_ in SHOTS[i]: SEG.append(('img' if kind=='full' else 'split',im,q,q+(t-a)*fr_)); q+=(t-a)*fr_
        SEG[-1]=SEG[-1][:3]+(t,)
    else: SEG.append(('img',i+1,a,t))
a=t; t+=0.35
for i in CFG["cta_spoken"]: VO.append((t,i)); t+=d[i]+0.25  # الدعوة مكتوبة على الكارت، من غير ترجمة
t+=CFG.get('end_hold',0.35); SEG.append(('end',None,a,t)); T=t
SFX=[]
for k,s in enumerate(SEG):
    if k and CFG.get('page_flip',False): SFX.append((s[2]-0.1,'تقليب_ورق',0.4))
for sc,n,v,off,*_ in [x for x in CFG['sfx'] if 'gasp' not in x[1]]:
    st=[x for x in VO if x[1]==sc-1][0][0]; SFX.append((st+off,n,v))
if CFG.get('end_cheer'): SFX.append((SEG[-1][2]+0.4,'sfx2/cheer.wav',0.5))  # 16/12 محمد: الهتاف بيتسمع صرخة ⇒ مقفول
CARDS=[]
for j,x in enumerate(CFG['sfx']):
    if len(x)>4 and x[4]:
        st=[v for v in VO if v[1]==x[0]-1][0][0]+x[3]; CARDS.append((st,st+1.4,f'sfxcard_{j}.png'))
ASK=CFG.get('ask')  # v3: طلب واحد على الشاشة قبل وسيط ثواني المشاهدة {text,at_s,secs}
if ASK: CARDS.append((ASK['at_s'],ASK['at_s']+ASK.get('secs',2.5),'ask.png'))
# ---- الترجمة: عادية (السطر كله)، أو captions=short: سطر واحد قصير والكلمة المنطوقة ملوّنة بتوقيت whisper
def word_times(i,ws):
    """توقيت كل كلمة من whisper على الصوت النهائي. لو مش متاح أو العدد مختلف: توزيع على طول الكلمة."""
    import base64,difflib,urllib.request
    n=lambda x: re.sub(r'[^\u0621-\u064A]','',re.sub('[أإآ]','ا',x).replace('ى','ي').replace('ة','ه'))
    tot=sum(len(n(w))+1 for w in ws); c=0; est=[]
    for w in ws: est.append(c/tot*d[i]); c+=len(n(w))+1
    if not os.environ.get('CF_TOKEN'): return est,False
    cache=f'{D}/lines_fast/{i:02d}.words.json'
    if not os.path.exists(cache):
        rq=urllib.request.Request(f"https://api.cloudflare.com/client/v4/accounts/{os.environ['CF_ACCOUNT']}/ai/run/@cf/openai/whisper-large-v3-turbo",data=json.dumps({'audio':base64.b64encode(open(f'{D}/lines_fast/{i:02d}.wav','rb').read()).decode(),'language':'ar'}).encode(),headers={'Authorization':f"Bearer {os.environ['CF_TOKEN']}",'Content-Type':'application/json','User-Agent':'curl/8'})
        res=json.load(urllib.request.urlopen(rq,timeout=120))['result']; json.dump([(x['word'],x['start'],x['end']) for g in res.get('segments',[]) for x in g.get('words',[])],open(cache,'w'),ensure_ascii=False)
    W_=json.load(open(cache)); out=[None]*len(ws)
    for tag,a0,a1,b0,b1 in difflib.SequenceMatcher(None,[n(w) for w in ws],[n(w[0]) for w in W_]).get_opcodes():
        if tag=='equal' or (tag=='replace' and a1-a0==b1-b0):
            for k in range(a1-a0): out[a0+k]=W_[b0+k][1]
    hit=sum(x is not None for x in out)
    for k in range(len(ws)):  # كلمة whisper دمجها: بين جيرانها
        if out[k] is None:
            p_=out[k-1] if k else 0; nx=next((x for x in out[k+1:] if x is not None),d[i]); out[k]=p_+(nx-p_)/2 if k else 0
    print(f'ترجمة سطر {i}: {hit}/{len(ws)} كلمة بتوقيت whisper'); return out,True
CAPW={}
if CFG.get('captions')=='short':
    CAP0,CAP=CAP,[]
    for i,(a,b,txt) in enumerate(CAP0):
        ws=txt.split(' '); st,_=word_times(i,ws); grp=[]
        for k,w in enumerate(ws):  # الجملة بين علامتين ترقيم، وبتتقسّم بالتساوي على سطور بحد أقصى 3 كلمات (مافيش كلمة لوحدها)
            if not grp or ws[k-1][-1] in '،!؟:…': grp.append([])
            grp[-1].append(k)
        grp=[list(map(int,x)) for g in grp for x in np.array_split(g,max(-(-len(g)//3),2 if len(g)>1 and len(' '.join(ws[k] for k in g))>21 else 1))]  # 31/12: 3 كلمات طوال بيخرجوا من الكادر
        for gi,g in enumerate(grp):
            s0=a+(st[g[0]] if gi else 0); e0=a+st[grp[gi+1][0]] if gi+1<len(grp) else b
            CAPW[len(CAP)]=[a+st[k] for k in g]; CAP.append((s0,e0,' '.join(ws[k] for k in g)))
# ---- الطبقات
SW=1240; SES=None
def layer(i):
    global SES
    p=f'{D}/final/s{i:02d}.jpg'; img=cv2.imread(p); sh=int(SW*img.shape[0]/img.shape[1]); img=cv2.resize(img,(SW,sh),interpolation=cv2.INTER_CUBIC)
    mp=f'{D}/final/m{i:02d}.png'
    if not os.path.exists(mp):
        from rembg import remove,new_session; from PIL import Image
        if SES is None: SES=new_session('isnet-general-use')
        remove(Image.open(p).convert('RGB'),session=SES,only_mask=True).save(mp)
    m=cv2.resize(cv2.imread(mp,0),(SW,sh)); hard=(m>110).astype(np.uint8)*255
    bg=cv2.inpaint(img,cv2.dilate(hard,np.ones((25,25),np.uint8)),9,cv2.INPAINT_TELEA); bg=cv2.GaussianBlur(bg,(0,0),2)
    a=cv2.GaussianBlur(hard,(0,0),2.2).astype(np.float32)/255
    f=lambda x: cv2.cvtColor(x,cv2.COLOR_BGR2RGB).astype(np.float32)
    return f(bg),f(img),a[...,None]
LAY={}
def get(i):
    if i not in LAY:
        for k in list(LAY):
            if k<i-1 and not SHOTS: del LAY[k]
        LAY[i]=layer(i)
    return LAY[i]
def warp(im,s,dx,dy):
    h,w=im.shape[:2]; M=np.float32([[s,0,W/2-s*w/2+dx],[0,s,H/2-s*h/2+dy]])
    r=cv2.warpAffine(im,M,(W,H),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT); return r[...,None] if r.ndim==2 else r
vy,vx=np.mgrid[0:H,0:W]; VIG=(1-0.35*(((vx-W/2)**2+(vy-H/2)**2)/(H*H/3))**1.2)[...,None].astype(np.float32)
cream=np.zeros((H,W,3),np.float32); cream[:]=(246,236,217)
OV=f'{D}/ov'; ovc={}
def O(n):
    if n not in ovc:
        im=cv2.imread(f'{OV}/{n}',cv2.IMREAD_UNCHANGED); ovc[n]=(cv2.cvtColor(im[:,:,:3],cv2.COLOR_BGR2RGB).astype(np.float32),im[:,:,3:4].astype(np.float32)/255)
    return ovc[n]
def over(fr,n,op=1.0): rgb,a=O(n); a=a*op; return fr*(1-a)+rgb*a
FOC=CFG.get('focus',{})  # مركز الوش (0–1 من ارتفاع الصورة) للنص المقسوم
HALF={}
def half(i,z):
    if i not in HALF: HALF[i]=cv2.cvtColor(cv2.imread(f'{D}/final/s{i:02d}.jpg'),cv2.COLOR_BGR2RGB)
    im=HALF[i]; h,w=im.shape[:2]; hh=H//2; f=FOC.get(str(i),{}); cw=w*f.get('w',1.0)/z; ch=cw*hh/W; cx=w*f.get('x',0.5); cy=h*f.get('y',0.4)
    x0=min(max(0,cx-cw/2),w-cw); y0=min(max(0,cy-ch/2),h-ch); k=W/cw
    return cv2.warpAffine(im,np.float32([[k,0,-x0*k],[0,k,-y0*k]]),(W,hh),flags=cv2.INTER_CUBIC,borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
def segf(sg,t):
    kind,i,a,b=sg; p=min(1,max(0,(t-a)/(b-a))); e=p*p*(3-2*p)
    if kind=='split':
        fr=np.concatenate([half(i[0],1.0+0.05*e),half(i[1],1.05-0.05*e)]); fr[H//2-7:H//2+7]=(255,255,255); return fr
    if kind=='end':
        rgb,al=O('end.png'); op=min(1,max(0,(t-a)/0.4)); return cream*(1-al*op)+rgb*al*op
    bg,img,al=get(i); base=max(W/img.shape[1],H/img.shape[0]); dr=1 if i%2 else -1; zi=1 if i%3 else -1
    sb=base*(1.04+0.04*e if zi>0 else 1.08-0.04*e); sf=base*(1.04+0.09*e if zi>0 else 1.13-0.09*e)
    B=warp(bg,sb,-14*e*dr,-6*e); F=warp(img,sf,18*e*dr,-14*e); A=warp(al,sf,18*e*dr,-14*e)
    return (B*(1-A)+F*A)*VIG
def frame(t):
    k=next((j for j,s in enumerate(SEG) if s[2]<=t<s[3]),0 if t<SEG[0][3] else len(SEG)-1); fr=segf(SEG[k],t)
    if k+1<len(SEG) and t>SEG[k+1][2]-0.3 and (not SHOTS or SEG[k+1][0]=='end'): q=(t-(SEG[k+1][2]-0.3))/0.3; fr=fr*(1-q)+segf(SEG[k+1],SEG[k+1][2]+0.001)*q
    if t<CFG['hook_secs']: fr=over(fr,'hook.png',max(0,min(1,(CFG['hook_secs']-t)/0.3)))
    for ci,(a,b,txt) in enumerate(CAP):
        if a<=t<b:
            ws=txt.split(' '); w=max(0,sum(x<=t for x in CAPW[ci])-1) if ci in CAPW else min(len(ws)-1,int((t-a)/(b-a)*len(ws))); op=1 if ci in CAPW else min(1,(t-a)/0.12,(b-t)/0.12); fr=over(fr,f'cap_{ci}_{w}.png',op)
    for a,b,n in CARDS:
        if a<=t<b: fr=over(fr,n,min(1,(t-a)/0.12,(b-t)/0.15))
    return np.clip(over(fr,'ai.png'),0,255).astype(np.uint8)
def overlays():
    css=re.search(r"<style>(.*?)</style>",open(f'{HERE}/fonts_base.html',encoding='utf-8').read(),re.S).group(1); faces="\n".join(re.findall(r"@font-face\s*\{[^}]*\}",css))
    pg=lambda body:f"""<html dir=rtl><head><meta charset=utf-8><style>{faces}
body{{margin:0;width:{W}px;height:{H}px;background:transparent;font-family:'Cairo';overflow:hidden;position:relative}}
.cap{{position:absolute;left:70px;right:{70 if CAPW else 150}px;bottom:{330 if CAPW else 430}px;text-align:center;font-weight:900;white-space:{'nowrap' if CAPW else 'normal'};font-size:{80 if CAPW else 58}px;line-height:1.45;color:#fff;text-shadow:0 0 6px #000,0 3px 0 #2a1a0a,3px 0 0 #2a1a0a,-3px 0 0 #2a1a0a,0 -3px 0 #2a1a0a,0 6px 18px rgba(0,0,0,.6)}}
.on{{color:#ffd54a}} .ai{{position:absolute;top:150px;left:36px;font-size:30px;background:rgba(0,0,0,.55);color:#fff;padding:8px 18px;border-radius:14px;font-weight:700}}
.hook{{position:absolute;top:{CFG.get('hook_top',250)}px;left:60px;right:60px;text-align:center;font-family:'Lalezar';font-size:92px;line-height:1.25;color:#fff;text-shadow:0 0 8px #000,0 5px 0 #c0663a,0 8px 24px rgba(0,0,0,.6)}}
.pill{{display:inline-block;background:#c0663a;border:6px solid #fff;border-radius:40px;padding:4px 48px;text-shadow:none;box-shadow:0 8px 24px rgba(0,0,0,.35)}}
.card{{position:absolute;inset:0;display:flex;flex-direction:column;justify-content:flex-start;align-items:center;text-align:center;padding:300px 70px 0}}
.pic{{width:400px;height:400px;border-radius:50%;object-fit:cover;border:10px solid #fff;box-shadow:0 10px 30px rgba(0,0,0,.2)}}
.h{{font-family:'Lalezar';font-size:84px;line-height:1.25;color:#c0663a;margin-top:40px}} .sub{{font-size:46px;color:#3b2a1a;font-weight:700;line-height:1.55;margin-top:14px}}
.btn{{margin-top:40px;background:#c0663a;color:#fff;font-weight:900;font-size:56px;padding:18px 50px;border-radius:60px}} .off{{margin-top:26px;font-size:42px;color:#2e7d32;font-weight:900}}
.small{{font-size:30px;color:#7a5a3a;margin-top:30px}}
.sfx{{position:absolute;top:{CFG.get('sfx_top',250)}px;left:0;right:0;text-align:center}} .sfx span{{display:inline-block;background:#fff;color:#c0663a;font-family:'Lalezar';font-size:70px;padding:10px 44px;border-radius:40px;border:6px solid #c0663a;transform:rotate(-4deg);box-shadow:0 8px 20px rgba(0,0,0,.25)}}
.ask{{position:absolute;top:250px;left:60px;right:60px;text-align:center}} .ask span{{display:inline-block;background:#c0663a;color:#fff;font-weight:900;font-size:50px;line-height:1.4;padding:14px 44px;border-radius:50px;border:5px solid #fff;box-shadow:0 8px 20px rgba(0,0,0,.3)}}
</style></head><body>{body}</body></html>"""
    J=[]
    for i,(a,b,txt) in enumerate(CAP):
        ws=txt.split(' ')
        for k in range(len(ws)): J.append((f'cap_{i}_{k}.png',pg("<div class='cap'>"+" ".join(f"<span class='{'on' if j==k else ''}'>{w}</span>" for j,w in enumerate(ws))+"</div>")))
    for j,x in enumerate(CFG['sfx']):
        if len(x)>4 and x[4]: J.append((f'sfxcard_{j}.png',pg(f"<div class='sfx'><span>{x[4]}</span></div>")))
    if CFG.get('ask'): J.append(('ask.png',pg(f"<div class='ask'><span>{CFG['ask']['text']}</span></div>")))
    J.append(('ai.png',pg("<div class='ai'>معمول بالذكاء الاصطناعي</div>")))
    J.append(('hook.png',pg(f"<div class='hook'><span class='{'pill' if CFG.get('hook_pill') else ''}'>{CFG['hook']}</span></div>")))
    shutil.copy(CFG['end_pic'],f'{OV}/pic.jpg') if os.path.isdir(OV) else None
    c=CFG['end']; J.append(('end.png',pg(f"<div class='card'><img class='pic' src='pic.jpg'><div class='h'>{c['h']}</div><div class='sub'>{c['sub']}</div><div class='btn'>{c['btn']}</div><div class='off'>{c['off']}</div><div class='small'>{c['small']}</div></div>")))
    from playwright.sync_api import sync_playwright
    exe=os.environ.get('CHROME','/opt/pw-browsers/chromium-1243/chrome-linux64/chrome')
    with sync_playwright() as p:
        b=p.chromium.launch(executable_path=exe if os.path.exists(exe) else None); P=b.new_page(viewport={'width':W,'height':H})
        for n,h in J:
            open(f'{OV}/x.html','w',encoding='utf-8').write(h); P.goto('file://'+f'{OV}/x.html'); P.evaluate('document.fonts.ready'); P.wait_for_timeout(50); P.screenshot(path=f'{OV}/{n}',omit_background=True)
        b.close()
os.makedirs(OV,exist_ok=True); overlays()
if '--stills' in sys.argv:
    for tt in [float(x) for x in sys.argv[sys.argv.index('--stills')+1].split(',')]: cv2.imwrite(f'{D}/still_{tt:05.1f}.jpg',cv2.cvtColor(frame(tt),cv2.COLOR_RGB2BGR))
    print('T',round(T,2)); sys.exit()
vid=OUT+'.v.mp4'
p=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-c:v','libx264','-crf','19','-preset','medium','-pix_fmt','yuv420p',vid],stdin=subprocess.PIPE)
for n in range(int(T*FPS)): p.stdin.write(frame(n/FPS).tobytes())
p.stdin.close(); p.wait()
SF=f'{HERE}/sfx/'; ins=[]; fl=[]
for i,(a,n,v) in enumerate(SFX):
    ins+=['-i',(n if n.startswith('/') else f'{HERE}/{n}' if '/' in n else SF+n+'.mp3')]; ms=int(max(0,a)*1000); fl.append(f'[{i+1}]volume={v},adelay={ms}|{ms}[s{i}]')
k=len(SFX)
for j,(a,i) in enumerate(VO):
    ins+=['-i',f'{D}/lines_fast/{i:02d}.wav']; ms=int(a*1000); fl.append(f'[{k+j+1}]aresample=48000,adelay={ms}|{ms}[v{j}]')
lab=''.join(f'[v{j}]' for j in range(len(VO)))+''.join(f'[s{i}]' for i in range(k))
fl.append(f'anullsrc=r=48000:cl=stereo,atrim=0:{T}[z];[z]{lab}amix=inputs={k+len(VO)+1}:normalize=0,loudnorm=I=-14:TP=-1.5[a]')
subprocess.run(['ffmpeg','-v','error','-y','-i',vid]+ins+['-filter_complex',';'.join(fl),'-map','0:v','-map','[a]','-c:v','copy','-c:a','aac','-ar','48000','-b:a','192k','-t',str(T),'-movflags','+faststart',OUT],check=True)
os.remove(vid); json.dump({'T':round(T,2),'sfx':[(round(a,2),n) for a,n,v in SFX],'cards':[(round(a,2),round(b,2),c) for a,b,c in CARDS]},open(OUT+'.json','w'),ensure_ascii=False); print('done',round(T,1),'s')
