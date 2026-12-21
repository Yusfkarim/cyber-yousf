import pathlib, re, shutil
P = pathlib.Path("/data/muse-workspace/projects/opencode-linux-app")
chat = P / "app/assets/claude-chat.py"
s = chat.read_text(encoding="utf-8")
orig = s
shutil.copy(chat, str(chat) + ".bak-3.19")
for f in ("app/AndroidManifest.xml", "build.sh"):
    shutil.copy(P / f, str(P / f) + ".bak-3.19")

def rep(old, new, cnt=1):
    global s
    assert s.count(old) >= cnt, "missing: " + old[:100]
    s = s.replace(old, new, cnt)

def repre(pat, new, cnt=1):
    global s
    s2, n = re.subn(pat, lambda m, _n=new: _n, s, count=cnt, flags=re.S)
    assert n == cnt, "regex missing: " + pat[:100] + " n=" + str(n)
    s = s2

# ---------- 1) remove Ctrl+arrows row + / button (HTML + CSS + JS) ----------
rep('<div id="ctl"><button id="ctrlb" title="Ctrl">Ctrl</button>'
    '<button id="upb" title="up">↑</button>'
    '<button id="downb" title="down">↓</button>'
    '<button id="leftb" title="left">←</button>'
    '<button id="rightb" title="right">→</button>'
    '<button id="slashb" title="Commands /">/</button></div>\n', '')
# old ctl + slashmenu CSS block, replaced by the 3.20 design below
repre(r'#ctl\{direction:ltr;.*?\.slashitem \.desc\{[^}]*\}\n', '')

# ---------- 2) 3.20 CSS: slash menu + professional step cards ----------
CSS = r'''
/* ===== 3.20: slash menu (typing /) + professional live steps ===== */
@keyframes slashin{from{opacity:0;transform:translateY(14px) scale(.985)}
 to{opacity:1;transform:none}}
@keyframes cyprog{from{background-position:0 0}to{background-position:220px 0}}
@keyframes cyspin{to{transform:rotate(360deg)}}
@keyframes cyblink{0%,49%{opacity:1}50%,100%{opacity:0}}
@keyframes cydot{0%,80%,100%{transform:translateY(0);opacity:.45}
 40%{transform:translateY(-4px);opacity:1}}
#slashmenu{position:fixed;left:12px;right:12px;bottom:116px;z-index:25;
 display:none;max-height:52vh;overflow-y:auto;overscroll-behavior:contain;
 -webkit-overflow-scrolling:touch;touch-action:pan-y;
 background:linear-gradient(180deg,rgba(26,24,23,.97),rgba(17,17,17,.97));
 border:1px solid #3a332e;border-radius:18px;padding:6px;
 box-shadow:0 18px 48px rgba(0,0,0,.68),inset 0 1px 0 rgba(255,255,255,.05);
 backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);
 scrollbar-width:thin;scrollbar-color:#4a3a30 transparent}
#slashmenu.open{display:block;animation:slashin .22s cubic-bezier(.2,.9,.25,1.15)}
#slashmenu::-webkit-scrollbar{width:5px}
#slashmenu::-webkit-scrollbar-thumb{background:#4a3a30;border-radius:99px}
.slashhead{position:sticky;top:-6px;z-index:2;display:flex;align-items:center;
 justify-content:space-between;gap:10px;padding:9px 12px 8px;margin:-6px -6px 4px;
 background:linear-gradient(180deg,#211b17,#1a1614);
 border-bottom:1px solid #33291f;border-radius:18px 18px 0 0}
.slashhead-t{color:#f0c9b4;font-size:15px;font-weight:700}
.slashcount{flex:none;direction:ltr;color:#9a8a7d;font-size:12.5px;
 background:#141210;border:1px solid #33291f;border-radius:999px;padding:1px 9px}
.slashitem{display:flex;align-items:center;gap:10px;width:100%;text-align:left;
 background:transparent;border:1px solid transparent;border-radius:12px;
 padding:9px 10px;cursor:pointer;font-family:inherit;min-height:48px;
 transition:background .15s ease,border-color .15s ease,transform .15s ease}
.slashitem:active{background:#2e1f17;transform:scale(.99)}
.slashitem.sel{background:linear-gradient(90deg,rgba(217,119,87,.20),rgba(217,119,87,.06));
 border-color:rgba(217,119,87,.45)}
.slashic{flex:none;width:30px;height:30px;border-radius:9px;display:inline-flex;
 align-items:center;justify-content:center;color:#e8a184;background:#241a14;
 border:1px solid #3d2b20}
.slashic svg{width:16px;height:16px}
.slashitem .cmd{flex:none;direction:ltr;color:#f2b894;font-size:15.5px;
 font-weight:700;font-family:CyberTerm,ui-monospace,monospace}
.slashitem .desc{flex:1;min-width:0;color:#a79c92;font-size:13.5px;line-height:1.45}
.slashitem .kbd{flex:none;direction:ltr;color:#cbb9a8;font-size:12px;
 background:#1d1a18;border:1px solid #3a332e;border-bottom-width:2px;
 border-radius:6px;padding:1px 7px}
.slashempty{padding:16px 12px;color:#9a8a7d;font-size:15px;text-align:center}
#promptbox{transition:border-color .2s ease,box-shadow .2s ease}
#promptbox:focus-within{border-color:#d97757;
 box-shadow:0 0 0 3px rgba(217,119,87,.16),0 6px 22px rgba(0,0,0,.35)}
#stopside{bottom:124px}
/* step cards: full width, terminal look, SVG icons, smooth motion */
.line{animation:cyin .35s cubic-bezier(.2,.8,.3,1)}
.think .mark,.tool .mark{display:none}
.think .body,.tool .body{position:relative;overflow:hidden;border-radius:16px;
 padding:12px 14px 13px;
 background:linear-gradient(180deg,#1a1714 0%,#121212 55%,#0f0f0f 100%);
 border:1px solid #2e2822;border-inline-start:3px solid #d97757;
 box-shadow:0 8px 26px rgba(0,0,0,.42),inset 0 1px 0 rgba(255,255,255,.045)}
.tool-bash .body{border-inline-start-color:#4ec9a2}
.tool-write .body{border-inline-start-color:#e8a184}
.tool-read .body{border-inline-start-color:#7ab8ff}
.tool-search .body{border-inline-start-color:#c792ea}
.tprog{position:absolute;top:0;left:0;right:0;height:3px;
 background:linear-gradient(90deg,transparent,#d97757,#f2b894,#d97757,transparent);
 background-size:220px 100%;animation:cyprog 1.1s linear infinite}
.tool-bash .tprog{background:linear-gradient(90deg,transparent,#2f9e78,#7ee2c4,#2f9e78,transparent);background-size:220px 100%}
.tool-read .tprog{background:linear-gradient(90deg,transparent,#4a86c9,#a8d2ff,#4a86c9,transparent);background-size:220px 100%}
.tool-search .tprog{background:linear-gradient(90deg,transparent,#8b5cc9,#dcb8ff,#8b5cc9,transparent);background-size:220px 100%}
.tool.done .tprog{animation:none;background:#2f9e78;opacity:.75}
.tool.errd .tprog{animation:none;background:#c94a3f;opacity:.9}
.tool .thead{display:flex;align-items:center;gap:10px;flex-wrap:nowrap}
.tool .ticon{flex:none;width:36px;height:36px;border-radius:11px;
 display:inline-flex;align-items:center;justify-content:center;
 background:linear-gradient(145deg,#2b2019,#1b1512);border:1px solid #453227;
 color:#f2b894;box-shadow:inset 0 1px 0 rgba(255,255,255,.07)}
.tool .ticon svg{width:20px;height:20px}
.tool-bash .ticon{color:#7ee2c4;background:linear-gradient(145deg,#17352c,#101d19);border-color:#24584a}
.tool-read .ticon{color:#a8d2ff;background:linear-gradient(145deg,#1a2c42,#111a26);border-color:#2c4a6e}
.tool-search .ticon{color:#dcb8ff;background:linear-gradient(145deg,#2c1e42,#1a1226);border-color:#4a3570}
.tool .tmeta{flex:1;min-width:0;display:flex;flex-direction:column;line-height:1.35}
.tool .tname{font-weight:700;color:#fff;direction:ltr;text-align:left;
 font-size:16.5px;font-family:CyberTerm,ui-monospace,monospace;
 white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tool .tkind{color:#9a8a7d;font-size:12.5px}
.tool .tstate{margin-inline-start:auto;flex:none;display:inline-flex;
 align-items:center;gap:6px;background:#171512;border:1px solid #38302a;
 border-radius:999px;padding:3px 11px;font-size:13px;color:#cbb9a8;direction:ltr}
.tool .tstate svg{width:14px;height:14px}
.tool .tstate.run{color:#f2b894;border-color:#5a3524;animation:none}
.tool .tstate.run svg{animation:cyspin .9s linear infinite}
.tool .tstate.ok{color:#7ee2c4;border-color:#24584a}
.tool .tstate.bad{color:#ff9d8a;border-color:#5a2b28}
.tool .targ{display:block;direction:ltr;text-align:left;margin-top:9px;
 color:#b9c4be;font-size:13.5px;line-height:1.55;word-break:break-all;
 background:rgba(255,255,255,.035);border:1px solid rgba(255,255,255,.06);
 border-radius:9px;padding:5px 10px;font-family:CyberTerm,ui-monospace,monospace}
.tool .targ:empty{display:none}
.tprewrap{margin-top:9px;border:1px solid #22302a;border-radius:11px;
 overflow:hidden;background:#070b09}
.tool-write .tprewrap{border-color:#3a2c20;background:#0d0a08}
.tool-read .tprewrap{border-color:#22344a;background:#080b10}
.tool-search .tprewrap{border-color:#32244a;background:#0b0810}
.tprehead{display:flex;align-items:center;gap:8px;padding:6px 11px;
 background:rgba(255,255,255,.035);border-bottom:1px solid rgba(255,255,255,.05)}
.tdots{display:inline-flex;gap:5px}
.tdots i{width:8px;height:8px;border-radius:50%;background:#c94a3f;display:block}
.tdots i:nth-child(2){background:#e0a83e}.tdots i:nth-child(3){background:#2f9e78}
.tprelabel{direction:ltr;color:#7d8a82;font-size:12px;
 font-family:CyberTerm,ui-monospace,monospace;white-space:nowrap;
 overflow:hidden;text-overflow:ellipsis}
.tool pre{margin:0;border:0;border-radius:0;background:transparent;
 padding:10px 12px;font-size:14px;line-height:1.6;max-height:42vh;
 scrollbar-width:thin;scrollbar-color:#33413a transparent}
.tool pre.tin{color:#b7e4c7}
.tool-write pre.tin{color:#f0d3b8}.tool-read pre.tin{color:#c3dcff}
.tool-search pre.tin{color:#e4ccff}
.treswrap{margin-top:9px;border:1px solid #26302a;border-radius:11px;
 overflow:hidden;background:#090d0b}
.treslabel{display:flex;align-items:center;gap:7px;margin:0;padding:6px 11px;
 color:#8fa398;font-size:12.5px;direction:ltr;text-align:left;
 background:rgba(255,255,255,.03);border-bottom:1px solid rgba(255,255,255,.05);
 font-family:CyberTerm,ui-monospace,monospace}
.treslabel svg{width:14px;height:14px;color:#4ec9a2}
.treswrap.err{border-color:#4a2622}
.treswrap.err .treslabel{color:#ff9d8a}
.treswrap.err .treslabel svg{color:#ff7b72}
.tool pre.tres{color:#cfe0d6}
.think .thead{display:flex;align-items:center;gap:10px;margin-bottom:7px}
.think .ticon{flex:none;width:36px;height:36px;border-radius:11px;
 display:inline-flex;align-items:center;justify-content:center;color:#f2b894;
 background:linear-gradient(145deg,#332016,#1e130d);border:1px solid #5a3524;
 box-shadow:inset 0 1px 0 rgba(255,255,255,.07)}
.think .ticon svg{width:20px;height:20px}
.think .tlabel{display:inline-flex;align-items:center;gap:8px;background:none;
 border:0;padding:0;margin:0;color:#f0c9b4;font-size:15px;font-weight:700}
.think .tdots2{display:inline-flex;gap:4px;align-items:center}
.think .tdots2 i{width:6px;height:6px;border-radius:50%;background:#d97757;
 display:block;animation:cydot 1.2s ease-in-out infinite}
.think .tdots2 i:nth-child(2){animation-delay:.15s}
.think .tdots2 i:nth-child(3){animation-delay:.3s}
.think.done .tdots2 i{animation:none;background:#4ec9a2;opacity:.8}
.think .ttext{color:#d8c9b4;font-size:16px;line-height:1.85}
.step .body{display:inline-flex;align-items:center;gap:8px;flex:none;
 width:fit-content;max-width:100%;background:linear-gradient(180deg,#191919,#121212);
 border:1px solid #2c2c2c;border-radius:999px;padding:6px 14px;
 color:#bdb4a8;font-size:14.5px;box-shadow:0 4px 16px rgba(0,0,0,.35)}
.stepic{display:inline-flex;color:#e8a184;flex:none}
.stepic svg{width:16px;height:16px}
.asst.streaming .body::after{content:"";display:inline-block;width:9px;
 height:19px;margin-inline-start:4px;vertical-align:-3px;border-radius:2px;
 background:#d97757;animation:cyblink 1s steps(1) infinite}
#spin{box-shadow:0 6px 20px rgba(0,0,0,.4)}
@media (prefers-reduced-motion:reduce){.line,#slashmenu.open{animation:none}
 .tprog,.tool .tstate.run svg,.think .tdots2 i,
 .asst.streaming .body::after{animation:none}}
'''
rep('</style></head><body>', CSS + '</style></head><body>')

# ---------- 3) SVG icons + tool/think/step rendering ----------
ICONS = r'''
const _svg=p=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '+
 'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '+
 'aria-hidden="true">'+p+'</svg>';
const ICON={
 bash:_svg('<path d="M4 17l6-5-6-5"/><path d="M12 19h8"/>'),
 write:_svg('<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/>'),
 read:_svg('<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20V4H6.5A2.5 2.5 0 0 0 4 6.5Z"/><path d="M4 19.5A2.5 2.5 0 0 0 6.5 22H20v-5"/>'),
 search:_svg('<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/>'),
 tool:_svg('<path d="M14.7 6.3a4.5 4.5 0 0 0-6 6L3 18l3 3 5.7-5.7a4.5 4.5 0 0 0 6-6L14 13l-3-3 3.7-3.7Z"/>'),
 think:_svg('<path d="M12 3l1.9 5.6L19.5 10l-5.6 1.9L12 17.5l-1.9-5.6L4.5 10l5.6-1.4Z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8Z"/>'),
 check:_svg('<path d="M20 6L9 17l-5-5"/>'),
 x:_svg('<path d="M18 6L6 18M6 6l12 12"/>'),
 spin:_svg('<path d="M21 12a9 9 0 1 1-6.2-8.6"/>'),
 out:_svg('<path d="M9 10l-5 5 5 5"/><path d="M20 4v7a4 4 0 0 1-4 4H4"/>'),
 info:_svg('<circle cx="12" cy="12" r="9"/><path d="M12 11v5"/><path d="M12 8h.01"/>'),
 slash:_svg('<path d="M16 4L8 20"/>')};
'''
rep("const toolBlocks={};", ICONS + "const toolBlocks={};")

rep(r"""function toolKind(name){const n=String(name||'').toLowerCase();
 if(/bash|shell|exec|command|terminal/.test(n))return['bash','\u276f_'];
 if(/write|edit|create|patch|apply/.test(n))return['write','\u270e'];
 if(/read|view|open|cat/.test(n))return['read','\u2630'];
 if(/search|grep|find|glob/.test(n))return['search','\u2315'];
 return['tool','\u2699']}""",
r"""function toolKind(name){const n=String(name||'').toLowerCase();
 if(/bash|shell|exec|command|terminal/.test(n))
  return['bash','تێرمیناڵ · Terminal','$ command'];
 if(/write|edit|create|patch|apply/.test(n))
  return['write','نووسینی فایل · Writing','writing'];
 if(/read|view|open|cat/.test(n))
  return['read','خوێندنەوە · Reading','reading'];
 if(/search|grep|find|glob/.test(n))
  return['search','گەڕان · Search','search'];
 return['tool','ئامراز · Tool','input']}""")

rep(r""" const b=line('tool tool-'+k[0],'\u25cf','');
 b.innerHTML='<span class="thead"><span class="ticon">'+k[1]+
  '</span><span class="tname">'+esc(name)+
  '</span> <span class="targ"></span> <span class="tstate run">'+
  esc(L.running||'Running')+'</span></span><pre class="tin"></pre>';""",
r""" const b=line('tool tool-'+k[0],'','');
 b.innerHTML='<span class="tprog"></span><span class="thead">'+
  '<span class="ticon">'+ICON[k[0]]+'</span>'+
  '<span class="tmeta"><span class="tname">'+esc(name)+'</span>'+
  '<span class="tkind">'+esc(k[1])+'</span></span>'+
  '<span class="tstate run"></span></span>'+
  '<span class="targ"></span>'+
  '<div class="tprewrap"><div class="tprehead">'+
  '<span class="tdots"><i></i><i></i><i></i></span>'+
  '<span class="tprelabel">'+esc(k[2])+'</span></div>'+
  '<pre class="tin"></pre></div>';""")

rep(r""" const tick=()=>{tb.state.textContent='\u25cf '+
  Math.max(0,Math.round((Date.now()-tb.start)/1000))+'s'};""",
r""" const tick=()=>{tb.state.innerHTML=ICON.spin+'<span>'+
  Math.max(0,Math.round((Date.now()-tb.start)/1000))+'s</span>'};""")

rep(r"""  w.innerHTML='<div class="treslabel">\u21b3 output</div><pre class="tres"></pre>';""",
r"""  w.innerHTML='<div class="treslabel">'+ICON.out+
   '<span>output · دەرچوون</span></div><pre class="tres"></pre>';""")

rep(r""" tb.state.textContent=(err?'\u2717':'\u2713')+' '+secs+'s';
 tb.state.className='tstate '+(err?'bad':'ok')}""",
r""" tb.state.innerHTML=(err?ICON.x:ICON.check)+'<span>'+secs+'s</span>';
 tb.state.className='tstate '+(err?'bad':'ok');
 if(tb.body._wrap)tb.body._wrap.classList.add(err?'errd':'done')}""")

rep(r""" if(!thinkBody){thinkBody=line('think','✻','');thinkText='';
  thinkBody.innerHTML='<span class="tlabel"><span class="dot"></span>'+
   esc(L.think||'Thinking')+
   '</span><div class="ttext" dir="auto"></div>'}""",
r""" if(!thinkBody){thinkBody=line('think','','');thinkText='';
  thinkBody.innerHTML='<span class="tprog"></span>'+
   '<span class="thead"><span class="ticon">'+ICON.think+'</span>'+
   '<span class="tlabel">'+esc(L.think||'Thinking')+
   '<span class="tdots2"><i></i><i></i><i></i></span></span></span>'+
   '<div class="ttext" dir="auto"></div>'}""")

rep(r"""else if(ev.t==='step'){if(ev.text)line('step','✻',ev.text)}""",
r"""else if(ev.t==='step'){if(ev.text)line('step','','',
     '<span class="stepic">'+ICON.info+'</span><span dir="auto">'+
     esc(ev.text)+'</span>')}""")

# streaming caret (CSS) instead of a literal block char
rep(r"const ensure=()=>{if(!cur)cur=line('asst','●','');return cur};",
    "const ensure=()=>{if(!cur){cur=line('asst streaming','●','')}return cur};")
rep(r"ensure().innerHTML=fmt(acc)+' ▌';scrollEnd()}",
    "ensure().innerHTML=fmt(acc);scrollEnd()}")
rep("thinkDone();if(cur)cur.innerHTML=fmt(acc)}",
    "thinkDone();if(cur){cur.innerHTML=fmt(acc);"
    "if(cur._wrap)cur._wrap.classList.remove('streaming')}}")

# ---------- 4) slash menu from typing / (filter + keyboard + touch) ----------
SLASH_JS = r'''const slashmenu=document.getElementById('slashmenu');
let slashItems=[],slashSel=0,slashLastQ=null;
function slashOpen(){return slashmenu.classList.contains('open')}
function closeSlash(){slashmenu.classList.remove('open');
 slashItems=[];slashLastQ=null}
function pickSlash(c){closeSlash();
 if(c[2]===2){inp.value=c[0]+' ';
  inp.dispatchEvent(new Event('input'));inp.focus();return}
 inp.value=c[0];go()}
function renderSlash(){
 const v=inp.value;
 if(!/^\/[\w-]*$/.test(v)){closeSlash();return}
 const q=v.slice(1).toLowerCase();
 if(q!==slashLastQ){slashSel=0;slashLastQ=q}
 slashItems=SLASH.filter(c=>!q||
  c[0].slice(1).toLowerCase().startsWith(q)||
  c[0].toLowerCase().includes(q)||c[1].toLowerCase().includes(q));
 slashSel=Math.min(slashSel,Math.max(0,slashItems.length-1));
 slashmenu.innerHTML='<div class="slashhead">'+
  '<span class="slashhead-t">فەرمانەکانی Claude</span>'+
  '<span class="slashcount">'+slashItems.length+' / '+SLASH.length+
  '</span></div>';
 if(!slashItems.length){
  const d=document.createElement('div');d.className='slashempty';
  d.textContent='هیچ فەرمانێک نەدۆزرایەوە';
  slashmenu.appendChild(d)}
 slashItems.forEach((c,i)=>{
  const b=document.createElement('button');b.type='button';
  b.className='slashitem'+(i===slashSel?' sel':'');
  b.innerHTML='<span class="slashic">'+ICON.slash+'</span>'+
   '<span class="cmd">'+esc(c[0])+'</span>'+
   '<span class="desc">'+esc(c[1])+'</span>'+
   (i===slashSel?'<span class="kbd">↵</span>':'');
  b.onmousedown=e=>e.preventDefault();
  b.onclick=()=>pickSlash(c);
  slashmenu.appendChild(b)});
 slashmenu.classList.add('open');
 const sel=slashmenu.querySelector('.slashitem.sel');
 if(sel)sel.scrollIntoView({block:'nearest'})}
function moveSlash(d){if(!slashItems.length)return;
 slashSel=(slashSel+d+slashItems.length)%slashItems.length;
 renderSlash()}
inp.addEventListener('input',renderSlash);
document.addEventListener('click',e=>{
 if(e.target!==inp&&!slashmenu.contains(e.target))closeSlash()});
'''
# replace old menu build + slashb + ctrl/arrows handlers entirely
repre(r"const slashmenu=document\.getElementById\('slashmenu'\);.*?"
      r"else if\(k\.length===1\)setCtrl\(false\)\}\);\n", SLASH_JS + "\n")

# keyboard: up/down/enter/tab/esc while the menu is open
rep(r"""inp.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){
 e.preventDefault();go()}});""",
r"""inp.addEventListener('keydown',e=>{
 if(slashOpen()){
  if(e.key==='ArrowDown'){e.preventDefault();moveSlash(1);return}
  if(e.key==='ArrowUp'){e.preventDefault();moveSlash(-1);return}
  if(e.key==='Escape'){e.preventDefault();closeSlash();return}
  if((e.key==='Enter'&&!e.shiftKey)||e.key==='Tab'){
   if(slashItems.length){e.preventDefault();
    pickSlash(slashItems[slashSel]);return}}}
 if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();go()}});""")

# sending closes the menu
rep("async function go(){const text=inp.value.trim();if(!text||busy)return;",
    "async function go(){const text=inp.value.trim();if(!text||busy)return;\n closeSlash();")

# ---------- 5) version 3.20 ----------
rep("v3.19 · Cyber Yousf", "v3.20 · Cyber Yousf")
rep('print("claude-chat 3.19 on', 'print("claude-chat 3.20 on')
assert "ctrlb" not in s and "slashb" not in s and 'id="ctl"' not in s
assert "renderSlash" in s and "ICON" in s and s.count("/help") >= 1
chat.write_text(s, encoding="utf-8")
print("claude-chat.py", len(orig), "->", len(s))

man = P / "app/AndroidManifest.xml"
m = man.read_text(encoding="utf-8")
assert 'versionCode="40"' in m and 'versionName="3.19"' in m
man.write_text(m.replace('versionCode="40"', 'versionCode="41"')
                 .replace('versionName="3.19"', 'versionName="3.20"'),
               encoding="utf-8")
b = P / "build.sh"
bs = b.read_text(encoding="utf-8")
assert "cyber-yousf-3.19.apk" in bs
b.write_text(bs.replace("cyber-yousf-3.19.apk", "cyber-yousf-3.20.apk")
               .replace("# v3.19:", "# v3.20:"), encoding="utf-8")
print("manifest 3.20/41, build.sh 3.20")

# ---------- 6) test / shot / verify for 3.20 ----------
t = (P / "test-3.19-sim.py").read_text(encoding="utf-8")
t = t.replace('check("UI v3.19", "v3.19" in html)',
              'check("UI v3.20", "v3.20" in html)')
t = t.replace('check("UI fonts+providers+ctl kept",',
              'check("UI fonts+providers kept, ctl+slash button removed, '
              'typed-slash menu + SVG steps",')
t = t.replace('and "provpanel" in html and "ctrlb" in html)',
              'and "provpanel" in html and "ctrlb" not in html\n'
              '          and "slashb" not in html and "renderSlash" in html\n'
              '          and "moveSlash" in html and "ICON" in html\n'
              '          and "<svg" in html and "18.5px" in html)')
assert "v3.20" in t and "ctrlb\" not in html" in t
(P / "test-3.20-sim.py").write_text(t, encoding="utf-8")

sh = (P / "shot319.py").read_text(encoding="utf-8")
sh = (sh.replace("cyber319shot", "cyber320shot")
        .replace("dummy-319", "dummy-320")
        .replace("18248", "18258").replace("14148", "14158")
        .replace("14098", "14108")
        .replace("/tmp/shot319.js", "/tmp/shot320.js"))
# richer mock: bash tool, then write_file tool, then final reply
sh = sh.replace(
    '        has_tool = any(m.get("role") == "tool" for m in msgs\n'
    '                       if isinstance(m, dict))',
    '        ntool = sum(1 for m in msgs if isinstance(m, dict)\n'
    '                    and m.get("role") == "tool")\n'
    '        has_tool = ntool >= 2')
sh = sh.replace(
    '        if has_tool:\n'
    '            ev({"choices": [{"delta": {"content":',
    '        if ntool == 1:\n'
    '            wargs = json.dumps({"file_path": "hello.txt",\n'
    '                "content": "سڵاو لە Cyber Yousf 3.20\\n"})\n'
    '            ev({"choices": [{"delta": {"reasoning_content":\n'
    '                "ئێستا فایلەکە دەنووسم…"}}]})\n'
    '            time.sleep(0.4)\n'
    '            ev({"choices": [{"delta": {"tool_calls": [{"index": 0,\n'
    '                "id": "call_write", "function": {"name": "write_file",\n'
    '                "arguments": wargs[:25]}}]}}]})\n'
    '            time.sleep(0.5)\n'
    '            ev({"choices": [{"delta": {"tool_calls": [{"index": 0,\n'
    '                "function": {"arguments": wargs[25:]}}]}}]})\n'
    '        elif has_tool:\n'
    '            ev({"choices": [{"delta": {"content":')
assert "call_write" in sh and "cyber320shot" in sh
(P / "shot320.py").write_text(sh, encoding="utf-8")

v = (P / "verify-3.19.py").read_text(encoding="utf-8")
v = (v.replace("3.19", "3.20").replace('versionCode="40"', 'versionCode="41"')
      .replace("cyber-yousf-3.18.apk", "cyber-yousf-3.19.apk")
      .replace("icon same as 3.18", "icon same as 3.19")
      .replace('b"v3.20"', 'b"v3.20", b"renderSlash", b"moveSlash",\n'
               '               b"<svg", b"slashhead"'))
v += ('print("ctl removed:", b"ctrlb" not in chat '
      'and b"slashb" not in chat)\n')
assert "3.20" in v and "renderSlash" in v
(P / "verify-3.20.py").write_text(v, encoding="utf-8")
print("test/shot/verify 3.20 written")
print("PATCH 3.20 OK")
