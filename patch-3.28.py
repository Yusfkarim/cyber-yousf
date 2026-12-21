#!/usr/bin/env python3
"""3.28: small scroll-to-top (1s) / scroll-to-bottom (0.25s) buttons,
right side near bottom, translucent, auto-hide at the ends."""
import io, os, shutil

ROOT = "/data/muse-workspace/projects/opencode-linux-app"
os.chdir(ROOT)

def read(p):
    return io.open(p, encoding="utf-8").read()

def write(p, t):
    io.open(p, "w", encoding="utf-8").write(t)

def sub(p, old, new, n=1):
    t = read(p)
    c = t.count(old)
    assert c == n, (p, c, old[:70])
    write(p, t.replace(old, new))

# backups
for p in ("app/AndroidManifest.xml", "build.sh", "app/assets/claude-chat.py",
          "README.md"):
    shutil.copy2(p, p + ".bak-3.27")

# version bump
sub("app/AndroidManifest.xml", 'android:versionCode="48"',
    'android:versionCode="49"')
sub("app/AndroidManifest.xml", 'android:versionName="3.27"',
    'android:versionName="3.28"')
sub("build.sh", "cyber-yousf-3.27.apk", "cyber-yousf-3.28.apk", n=2)
sub("build.sh", "# v3.27: Claude/FCC bundle", "# v3.28: Claude/FCC bundle")

CHAT = "app/assets/claude-chat.py"

CSS = """/* 3.28 scroll buttons: small, right side, translucent, auto-hide */
#scrollbtns{position:fixed;right:10px;z-index:32;display:flex;
 flex-direction:column;gap:8px;
 bottom:calc(108px + env(safe-area-inset-bottom))}
#scrollbtns button{width:38px;height:38px;border-radius:50%;padding:9px;
 background:rgba(38,34,31,.62);color:#e8a184;cursor:pointer;
 border:1px solid rgba(217,119,87,.55);
 box-shadow:0 4px 14px rgba(0,0,0,.45),inset 0 1px 0 rgba(255,255,255,.08);
 -webkit-backdrop-filter:blur(6px);backdrop-filter:blur(6px);
 transition:opacity .25s,transform .25s}
#scrollbtns button svg{width:100%;height:100%;display:block}
#scrollbtns button:active{transform:scale(.92)}
#scrollbtns button.hide{opacity:0;pointer-events:none;transform:scale(.8)}
"""
sub(CHAT, "#statusline{display:flex", CSS + "#statusline{display:flex")

HTML = ('<div id="scrollbtns">'
        '<button id="scrollup" class="hide" aria-label="\u0628\u06c6 \u0633\u06d5\u0631\u06d5\u0648\u06d5">'
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M5 15l7-7 7 7"/></svg></button>'
        '<button id="scrolldown" class="hide" aria-label="\u0628\u06c6 \u062e\u0648\u0627\u0631\u06d5\u0648\u06d5">'
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M5 9l7 7 7-7"/></svg></button></div>\n')
sub(CHAT, '<div id="modelpanel">', HTML + '<div id="modelpanel">')

JS = """
/* 3.28 scroll buttons: up = top in 1s, down = bottom in 0.25s */
(function(){
 const wrap=document.getElementById('scrollbtns'),
  up=document.getElementById('scrollup'),
  down=document.getElementById('scrolldown');
 const labels={ku:['\u0628\u06c6 \u0633\u06d5\u0631\u06d5\u0648\u06d5','\u0628\u06c6 \u062e\u0648\u0627\u0631\u06d5\u0648\u06d5'],
  ar:['\u0625\u0644\u0649 \u0627\u0644\u0623\u0639\u0644\u0649','\u0625\u0644\u0649 \u0627\u0644\u0623\u0633\u0641\u0644'],
  en:['Scroll to top','Scroll to bottom']};
 const lb=labels[LANG]||labels.ku;
 up.title=lb[0];up.setAttribute('aria-label',lb[0]);
 down.title=lb[1];down.setAttribute('aria-label',lb[1]);
 function target(){
  const sp=document.getElementById('sesspanel');
  return (sp&&sp.classList.contains('open'))?sp:term;
 }
 let lastScroll=0;
 function update(){
  const el=target(),max=el.scrollHeight-el.clientHeight;
  const idle=performance.now()-lastScroll>1400;
  wrap.style.bottom=(el===term)?'':'calc(18px + env(safe-area-inset-bottom))';
  up.classList.toggle('hide',idle||el.scrollTop<80);
  down.classList.toggle('hide',idle||max-el.scrollTop<80);
 }
 let raf=0;
 function animate(el,to,dur){
  cancelAnimationFrame(raf);
  const from=el.scrollTop,dist=to-from,t0=performance.now();
  if(!dist)return;
  const step=now=>{
   const p=Math.min(1,(now-t0)/dur),e=1-Math.pow(1-p,3);
   el.scrollTop=from+dist*e;
   if(p<1)raf=requestAnimationFrame(step);else update();
  };
  raf=requestAnimationFrame(step);
 }
 up.onclick=()=>animate(target(),0,1000);
 down.onclick=()=>{const el=target();animate(el,el.scrollHeight,250)};
 ['touchstart','wheel'].forEach(ev=>
  document.addEventListener(ev,()=>cancelAnimationFrame(raf),
   {passive:true,capture:true}));
 document.addEventListener('scroll',()=>{lastScroll=performance.now();update()},{passive:true,capture:true});
 window.addEventListener('resize',update);
 new MutationObserver(update).observe(document.body,
  {attributes:true,subtree:true,attributeFilter:['class']});
 update();setInterval(update,400);
})();
"""
sub(CHAT, "function scrollEnd(){term.scrollTop=term.scrollHeight}",
    "function scrollEnd(){term.scrollTop=term.scrollHeight}" + JS)

# README section at top of version notes
sub("README.md", "## v3.25 (2026-12-21) - beautiful Claude icon",
    "## v3.28 (2026-12-22) - scroll buttons\n"
    "- Two small translucent round buttons on the right side near the\n"
    "  bottom of the Claude chat (and sessions list): chevron up\n"
    "  smooth-scrolls to the very top in 1 second, chevron down to\n"
    "  the very bottom in 0.25 second. Auto-hide at the ends, never\n"
    "  cover the input box, text stays readable underneath.\n\n"
    "## v3.25 (2026-12-21) - beautiful Claude icon")

print("PATCH 3.28 OK")
