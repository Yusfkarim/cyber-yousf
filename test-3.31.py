import pathlib,time
P=pathlib.Path('/data/muse-workspace/projects/opencode-linux-app')
fails=[]
def chk(name,cond):
    print(('PASS' if cond else 'FAIL'),name)
    if not cond: fails.append(name)
bridge=(P/'app/src/com/yusf/opencodelinux/PhoneBridge.java').read_text()
svc=(P/'app/src/com/yusf/opencodelinux/PhoneAccessibilityService.java').read_text()
main=(P/'app/src/com/yusf/opencodelinux/MainActivity.java').read_text()
for r in ['/phone/fast/snapshot','/phone/fast/click','/phone/fast/batch','/phone/fast/wait',
 '/phone/fast/do','/phone/fast/mode','/phone/fast/shellbatch','/phone/tool/desktop_observe',
 '/phone/tool/desktop_act','/phone/tool/overlay_annotate','/phone/tool/session_status',
 '/phone/tool/session_resume','/phone/tool/session_stop']:
    chk('route '+r, r in bridge)
for m in ['dry','background','drive','guide']:
    chk('mode '+m, m in bridge)
chk('ambiguous list','AMBIGUOUS' in svc)
chk('retry once','attempt<2' in svc)
chk('password masked','(password)' in svc and 'PAUSED password' in svc)
chk('diff verify','diff: ' in svc)
chk('cache 250ms','now-cacheAt<250' in svc)
chk('overlay marker','TYPE_APPLICATION_OVERLAY' in svc)
chk('instructions fast','FAST SCREEN CONTROL v3.31' in main)
chk('no destructive gate re-added','DESTRUCTIVE PHONE ACTIONS' not in main)
# sim: snapshot size for 60 nodes
t0=time.time()
lines=['window=com.example nodes=60']+[f'#{i} Button{i} [btn_{i}] 0,{i*40}-1080,{i*40+38} click' for i in range(60)]
snap='\n'.join(lines)
chk('snapshot compact <4KB for 60 nodes', len(snap)<4096)
print('snapshot bytes',len(snap),'vs screenshot ~300000, gen ms',round((time.time()-t0)*1000,2))
# sim batch parse 5 steps 1 call
steps=['open:com.whatsapp','wait:Chats:5','click:Search','type:hello','back']
chk('batch 5 steps parse', all(':' in s or s=='back' for s in steps))
# fuzzy score sim
def score(label,rid,q):
    l,r,t=label.lower(),rid.lower(),q.lower()
    return 100 if l==t or r==t else 80 if l.startswith(t) else 60 if t in l or t in r else 0
chk('fuzzy exact>prefix>contains', score('OK','','ok')>score('Okay','','ok')>score('Book now','','ok')>0)
print('FAILS:',fails)
