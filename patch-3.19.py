import pathlib, re, shutil
P = pathlib.Path("/data/muse-workspace/projects/opencode-linux-app")
chat = P / "app/assets/claude-chat.py"
s = chat.read_text(encoding="utf-8")
orig = s

def rep(old, new, cnt=1):
    global s
    assert s.count(old) >= cnt, "missing: " + old[:90]
    s = s.replace(old, new, cnt)

def repre(pat, new, cnt=1, flags=0):
    global s
    s2, n = re.subn(pat, lambda m, _n=new: _n, s, count=cnt, flags=flags)
    assert n == cnt, "regex missing: " + pat[:90] + " n=" + str(n)
    s = s2

# ---- 1) fonts slightly smaller (20 -> 18.5 chat/input, steps 17 -> 16) ----
rep("#term{flex:1;overflow-y:auto;padding:14px 14px 10px;font-size:20px;line-height:2}",
    "#term{flex:1;overflow-y:auto;padding:14px 14px 10px;font-size:18.5px;line-height:1.9}")
rep("font-family:CyberNaskh,CyberVazir,CyberArabic,CyberTerm,ui-monospace,monospace;line-height:2.05}",
    "font-family:CyberNaskh,CyberVazir,CyberArabic,CyberTerm,ui-monospace,monospace;line-height:1.95}")
rep(".line{display:flex;gap:10px;margin:12px 0;align-items:flex-start}",
    ".line{display:flex;gap:9px;margin:10px 0;align-items:flex-start;animation:cyin .25s ease-out}")
rep(".sys .body{color:#8a8a8a;font-size:16px}", ".sys .body{color:#8a8a8a;font-size:15px}")
rep(".tool .body{font-size:17px}", ".tool .body{font-size:16px}")
rep("border-radius:6px;padding:9px 11px;overflow-x:auto;font-size:15px;line-height:1.55;",
    "border-radius:9px;padding:9px 11px;overflow-x:auto;font-size:14.5px;line-height:1.55;")
rep(".tres{color:#9a9a9a;font-size:16px}", ".tres{color:#b9c4be;font-size:15px}")
rep(".body code{direction:ltr;unicode-bidi:embed;background:#222;border-radius:4px;padding:1px 6px;font-size:17px}",
    ".body code{direction:ltr;unicode-bidi:embed;background:#222;border-radius:4px;padding:1px 6px;font-size:15.5px}")
rep("#spin{color:#d97757;font-size:18px;margin:10px 0;display:none}",
    "#spin{color:#e8a184;font-size:16.5px;margin:10px 0;display:none;background:#171310;border:1px solid #33241b;border-radius:999px;padding:6px 14px;width:fit-content}")
rep("#gt{color:#8a8a8a;font-size:21px;font-weight:700;line-height:1.7}",
    "#gt{color:#8a8a8a;font-size:19px;font-weight:700;line-height:1.7}")
rep("font-size:20px;line-height:1.95;font-family:CyberVazir",
    "font-size:18.5px;line-height:1.85;font-family:CyberVazir")
rep(".think .body{color:#a89a8c;font-size:17px;line-height:1.85}",
    ".think .body{color:#c9bda9;font-size:16px;line-height:1.8}")
rep("font-size:15.5px;word-break:break-all}", "font-size:14.5px;word-break:break-all}")
rep(".step .body{color:#8a8a8a;font-size:15.5px}", ".step .body{color:#9a9a9a;font-size:14.5px}")

# ---- 2) Ctrl+arrows: fixed side column -> row above input (stop-bar place) ----
rep("""#ctl{direction:ltr;position:fixed;left:7px;bottom:122px;display:flex;flex-direction:column;
 gap:5px;z-index:9;opacity:.5}
#ctl button{width:34px;height:34px;border-radius:50%;border:1px solid rgba(255,255,255,.14);
 background:rgba(28,28,28,.45);color:rgba(232,232,232,.6);font-size:15px;cursor:pointer;font-family:inherit}""",
    """#ctl{direction:ltr;display:flex;flex-direction:row;align-items:center;gap:6px;
 padding:3px 14px 5px;opacity:.55}
#ctl button{width:38px;height:32px;border-radius:999px;border:1px solid rgba(255,255,255,.14);
 background:rgba(28,28,28,.45);color:rgba(232,232,232,.65);font-size:15px;cursor:pointer;font-family:inherit}""")
rep("#ctl .row{display:flex;gap:5px}\n", "")
rep("#ctl #ctrlb{width:73px;border-radius:999px;font-size:13px;font-weight:700}",
    "#ctl #ctrlb{width:60px;border-radius:999px;font-size:13px;font-weight:700}")

# ---- 3) wide red stop bar -> small side stop button + beautiful step cards ----
rep("""#stopbar{display:none;padding:4px 14px 2px}
#stopbar.on{display:block}
#stopbtn{width:100%;background:#3a1712;color:#ff9d8a;border:1px solid #7a3325;
 border-radius:10px;padding:11px;font-size:17px;font-family:inherit;
 cursor:pointer;font-weight:700}
#stopbtn:active{background:#552016}
#stopbtn:disabled{opacity:.55}""",
    """/* 3.19: small side stop button (wide stop bar removed) */
#stopside{position:fixed;right:12px;bottom:158px;z-index:20;width:46px;height:46px;
 border-radius:50%;background:#3a1712;color:#ff9d8a;border:1px solid #7a3325;
 font-size:16px;font-family:inherit;cursor:pointer;display:none;
 box-shadow:0 5px 18px rgba(0,0,0,.55)}
#stopside.on{display:block}
#stopside:active{background:#552016}
#stopside:disabled{opacity:.55}
/* 3.19: beautiful live step cards (thinking / bash / write / tools) */
@keyframes cyin{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:none}}
@keyframes cypulse{0%,100%{opacity:1}50%{opacity:.3}}
.think .body,.tool .body{background:linear-gradient(180deg,#181512,#121212);
 border:1px solid #2c2620;border-inline-start:3px solid #d97757;border-radius:12px;
 padding:9px 12px;box-shadow:0 3px 14px rgba(0,0,0,.35)}
.tool-bash .body{border-inline-start-color:#4ec9a2}
.tool-write .body{border-inline-start-color:#e8a184}
.tool-read .body{border-inline-start-color:#7ab8ff}
.tool-search .body{border-inline-start-color:#c792ea}
.think .tlabel{display:inline-flex;align-items:center;gap:6px;background:#2a1c16;
 color:#e8a184;border:1px solid #5a3524;border-radius:999px;padding:2px 11px;
 font-size:13px;margin-bottom:5px}
.think .tlabel .dot{width:7px;height:7px;border-radius:50%;background:#d97757;
 animation:cypulse 1s infinite}
.think.done .tlabel .dot{animation:none;background:#4ec9a2}
.tool .thead{display:flex;align-items:center;gap:7px;flex-wrap:wrap}
.tool .ticon{flex:none;width:26px;height:26px;border-radius:8px;background:#222;
 border:1px solid #333;display:inline-flex;align-items:center;justify-content:center;
 font-size:13px;color:#e8a184}
.tool-bash .ticon{color:#4ec9a2}.tool-read .ticon{color:#7ab8ff}
.tool-search .ticon{color:#c792ea}
.tool .tname{font-weight:700;color:#fff;direction:ltr}
.tool .tstate{margin-inline-start:auto;flex:none;background:#1d1d1d;border:1px solid #333;
 border-radius:999px;padding:2px 10px;font-size:13px;color:#bdbdbd;direction:ltr}
.tool .tstate.run{color:#e8a184;border-color:#5a3524;animation:cypulse 1.2s infinite}
.tool .tstate.ok{color:#4ec9a2;border-color:#24584a;animation:none}
.tool .tstate.bad{color:#ff7b72;border-color:#5a2b28;animation:none}
.tool pre{background:#0a0f0d;border-color:#22302a}
.tool pre.tin{color:#b7e4c7}
.tool pre:empty{display:none}
.treswrap{margin-top:7px}
.treslabel{color:#7d8a82;font-size:12.5px;direction:ltr;text-align:left;margin-bottom:3px}
.treswrap.err .treslabel{color:#ff7b72}
.step .body{background:#141414;border:1px solid #262626;border-radius:999px;
 padding:4px 13px;width:fit-content;flex:none}
@media (prefers-reduced-motion:reduce){.line{animation:none}
 .think .tlabel .dot,.tool .tstate.run{animation:none}}""")
rep("/* 3.18 live steps: thinking, tool input/output, revert, stop */",
    "/* 3.19 live steps: thinking, tool input/output, revert, side stop */")

# HTML: ctl row + stopside exactly where ctl column + stop bar were
repre(r'<div id="ctl">.*?<div id="revmodal">',
      '<div id="ctl"><button id="ctrlb" title="Ctrl">Ctrl</button>'
      '<button id="upb" title="up">\u2191</button>'
      '<button id="downb" title="down">\u2193</button>'
      '<button id="leftb" title="left">\u2190</button>'
      '<button id="rightb" title="right">\u2192</button></div>\n'
      '<button id="stopside" title="Stop">\u25a0</button>\n'
      '<div id="revmodal">', flags=re.S)

# JS stop wiring: same real /stop, small side button only
rep("""const stopbar=document.getElementById('stopbar'),
 stopbtn=document.getElementById('stopbtn');""",
    "const stopbtn=document.getElementById('stopside');")
repre(r"stopbtn\.textContent=L\.stop\|\|'[^']*';",
      "stopbtn.title=L.stop||'Stop';", cnt=1)
rep("stopbar.classList.toggle('on',v);", "stopbtn.classList.toggle('on',v);")
repre(r"stopbtn\.disabled=false;stopbtn\.textContent=L\.stop\|\|'[^']*';",
      "stopbtn.disabled=false;stopbtn.textContent='\\u25a0';"
      "stopbtn.title=L.stop||'Stop';")
repre(r"stopbtn\.disabled=true;stopbtn\.textContent=L\.stopping\|\|'[^']*';",
      "stopbtn.disabled=true;stopbtn.textContent='\\u2026';")

# ---- 4) beautiful live tool/thinking rendering ----
repre(r"function toolBlock\(id,name,input\)\{.*?scrollEnd\(\);return tb\}",
      """function toolKind(name){const n=String(name||'').toLowerCase();
 if(/bash|shell|exec|command|terminal/.test(n))return['bash','\\u276f_'];
 if(/write|edit|create|patch|apply/.test(n))return['write','\\u270e'];
 if(/read|view|open|cat/.test(n))return['read','\\u2630'];
 if(/search|grep|find|glob/.test(n))return['search','\\u2315'];
 return['tool','\\u2699']}
function toolBlock(id,name,input){
 id=id||('t'+Math.random());
 if(toolBlocks[id])return toolBlocks[id];
 const k=toolKind(name);
 const b=line('tool tool-'+k[0],'\\u25cf','');
 b.innerHTML='<span class="thead"><span class="ticon">'+k[1]+
  '</span><span class="tname">'+esc(name)+
  '</span> <span class="targ"></span> <span class="tstate run">'+
  esc(L.running||'Running')+'</span></span><pre class="tin"></pre>';
 const tb={body:b,name:name,raw:'',start:Date.now(),timer:null,
  arg:b.querySelector('.targ'),state:b.querySelector('.tstate'),
  pre:b.querySelector('.tin'),out:null,outText:''};
 const tick=()=>{tb.state.textContent='\\u25cf '+(L.running||'Running')+' '+
  Math.max(0,Math.round((Date.now()-tb.start)/1000))+'s'};
 tick();tb.timer=setInterval(tick,1000);
 toolBlocks[id]=tb;
 if(input){tb.raw=input;tb.pre.textContent=unescU(input);
  tb.arg.textContent=toolSummary(name,input)}
 scrollEnd();return tb}""", flags=re.S)
repre(r"function toolOutput\(id,text,err\)\{.*?scrollEnd\(\)\}",
      """function toolOutput(id,text,err){
 const tb=toolBlocks[id]||toolBlock(id,'tool','');
 if(!tb.out){const w=document.createElement('div');
  w.className='treswrap'+(err?' err':'');
  w.innerHTML='<div class="treslabel">\\u21b3 output</div><pre class="tres"></pre>';
  tb.body.appendChild(w);tb.out=w.querySelector('pre');tb.outWrap=w}
 if(err&&tb.outWrap)tb.outWrap.classList.add('err');
 if(text){tb.outText+=text;tb.out.textContent=tb.outText;
  tb.out.scrollTop=tb.out.scrollHeight}
 if(err)tb.out.style.color='#ff7b72';scrollEnd()}""", flags=re.S)
repre(r"function toolDone\(id,err\)\{.*?\}\nlet thinkBody",
      """function toolDone(id,err){
 const tb=toolBlocks[id];if(!tb)return;
 if(tb.timer)clearInterval(tb.timer);
 const secs=Math.max(0,Math.round((Date.now()-tb.start)/1000));
 tb.state.textContent=(err?'\\u2717':'\\u2713')+' '+secs+'s';
 tb.state.className='tstate '+(err?'bad':'ok')}
let thinkBody""", flags=re.S)
rep("""thinkBody.innerHTML='<span class="tlabel">'+esc(L.think||'Thinking')+
   '</span><div class="ttext" dir="auto"></div>'""",
    """thinkBody.innerHTML='<span class="tlabel"><span class="dot"></span>'+
   esc(L.think||'Thinking')+
   '</span><div class="ttext" dir="auto"></div>'""")
repre(r"function thinkDone\(\)\{if\(thinkBody\)\{.*?\}\}",
      """function thinkDone(){if(thinkBody){
 thinkBody.querySelector('.ttext').textContent=thinkText;
 if(thinkBody._wrap)thinkBody._wrap.classList.add('done');
 thinkBody=null;thinkText=''}}""", flags=re.S)

rep("v3.18 \u00b7 Cyber Yousf", "v3.19 \u00b7 Cyber Yousf")
assert "stopbar" not in s and "stopbtn" in s and "stopside" in s
assert "font-size:18.5px" in s and "tool-bash" in s
shutil.copy(chat, str(chat) + ".bak-3.18")
chat.write_text(s, encoding="utf-8")
print("claude-chat.py", len(orig.encode()), "->", len(s.encode()))

man = P / "app/AndroidManifest.xml"
m = man.read_text(encoding="utf-8")
assert 'versionCode="39"' in m and 'versionName="3.18"' in m
shutil.copy(man, str(man) + ".bak-3.18")
man.write_text(m.replace('versionCode="39"', 'versionCode="40"')
                 .replace('versionName="3.18"', 'versionName="3.19"'),
               encoding="utf-8")
print("manifest 3.19/40")

b = P / "build.sh"
bs = b.read_text(encoding="utf-8")
assert "cyber-yousf-3.18.apk" in bs
shutil.copy(b, str(b) + ".bak-3.18")
b.write_text(bs.replace("cyber-yousf-3.18.apk", "cyber-yousf-3.19.apk")
               .replace("# v3.18: Claude/FCC bundle",
                        "# v3.19: Claude/FCC bundle"), encoding="utf-8")
print("build.sh 3.19")
print("PATCH 3.19 OK")
