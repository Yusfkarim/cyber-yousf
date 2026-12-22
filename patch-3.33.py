#!/usr/bin/env python3
"""Cyber Yousf 3.32 -> 3.33: copy button under each Claude answer.

Owner request (2026-12-22): in Claude Code chat, when the AI answers,
add a copy button under the message that copies ONLY the answer text
itself (not thinking, not tool cards, not UI labels).

Changes (surgical anchors, each must match exactly once):
  - app/assets/claude-chat.py
      * CSS .copyrow/.copybtn (small, warm charcoal/cream/terracotta)
      * L.copy / L.copied labels ku/ar/en
      * ICON.copy (inline SVG, two overlapping sheets)
      * addCopyBtn(wrap, text): button under the answer; copies the
        exact raw answer text (line breaks/markdown preserved) via
        the native CyberCopy bridge, else navigator.clipboard, else
        textarea fallback; label briefly becomes "copied".
      * Streaming: finishSeg() runs when a text segment completes
        (tool/question/error/stream end) and attaches the button to
        that segment with its exact accumulated text. Thinking and
        tool cards are separate elements and never included.
      * History: renderHist attaches the button to restored answers.
  - MainActivity.java: CyberCopy JavascriptInterface on the Claude
    WebView -> ClipboardManager (reliable on the phone; WebView
    clipboard API alone is not guaranteed on http://127.0.0.1).
  - AndroidManifest.xml versionCode 53->54, versionName 3.32->3.33
  - build.sh APK name cyber-yousf-3.33.apk
  - README.md 3.33 section

Nothing else changes: collapsed thinking, question/permission cards,
session handoff, scroll buttons, Prompt fix, providers, fast screen
control/MCP, Claude=terminal parity, ku/ar/en shell all stay. The
destructive-action confirmation gate removed in 3.30 is NOT re-added.
Anonymous-mask launcher icon and signer unchanged; installs over
3.32 keeping all data.
"""
import pathlib
import sys

P = pathlib.Path('/data/muse-workspace/projects/opencode-linux-app')
if not (P / 'app').exists():
    P = pathlib.Path(__file__).resolve().parent


def patch(rel, pairs):
    f = P / rel
    s = f.read_text(encoding='utf-8')
    for old, new in pairs:
        n = s.count(old)
        if n != 1:
            print('ANCHOR FAIL %s count=%d: %r' % (rel, n, old[:90]))
            sys.exit(1)
        s = s.replace(old, new)
    f.write_text(s, encoding='utf-8')
    print('patched', rel, len(pairs), 'anchors')


# ---------- claude-chat.py ----------
CSS = """.revbtn:disabled{opacity:.35}
.copyrow{display:flex;justify-content:flex-start;margin:2px 2px 8px;
 padding-inline-start:31px;animation:cyrev .32s cubic-bezier(.2,.9,.3,1.2)}
.copybtn{display:inline-flex;align-items:center;gap:6px;
 background:linear-gradient(180deg,#261b12,#171210);
 border:1px solid #4a3423;color:#f0c9b4;border-radius:999px;
 padding:5px 13px;font-size:13.5px;line-height:1.5;cursor:pointer;
 font-family:inherit;box-shadow:0 4px 14px rgba(0,0,0,.4),
 inset 0 1px 0 rgba(255,255,255,.05);
 transition:transform .15s ease,background .18s ease,border-color .18s ease}
.copybtn svg{width:14px;height:14px;flex:none;color:#d97757}
.copybtn:active{transform:scale(.95);background:#38220f;border-color:#d97757}
.copybtn.done{border-color:#7a9a5b;color:#cfe3b8}
.copybtn.done svg{color:#a3c585}
@media (prefers-reduced-motion:reduce){.copyrow{animation:none}}"""

COPY_JS = """function userLine(m){"""

ADD_COPY = """/* 3.33: copy button under each completed AI answer. Copies ONLY
   the exact raw answer text of that message segment (line breaks
   and markdown preserved) - never thinking, tool cards or labels. */
function addCopyBtn(wrap,text){
 if(!wrap||!text||!String(text).trim()||wrap._copyDone)return;
 wrap._copyDone=true;
 const row=document.createElement('div');row.className='copyrow';
 const btn=document.createElement('button');btn.className='copybtn';
 btn.type='button';
 btn.innerHTML=ICON.copy+'<span></span>';
 const lab=btn.querySelector('span');
 lab.textContent=L.copy||'Copy answer';
 btn.title=L.copy||'Copy answer';
 btn.setAttribute('aria-label',btn.title);
 let timer=0;
 btn.onclick=async()=>{
  const t=String(text);let ok=false;
  try{if(window.CyberCopy&&CyberCopy.copy){CyberCopy.copy(t);ok=true}}
  catch(e){}
  if(!ok){try{await navigator.clipboard.writeText(t);ok=true}catch(e){}}
  if(!ok){try{const ta=document.createElement('textarea');
   ta.value=t;ta.style.position='fixed';ta.style.opacity='0';
   document.body.appendChild(ta);ta.focus();ta.select();
   ok=document.execCommand('copy');ta.remove()}catch(e){}}
  if(ok){btn.classList.add('done');
   btn.innerHTML=ICON.check+'<span></span>';
   btn.querySelector('span').textContent=L.copied||'Copied \\u2713';
   clearTimeout(timer);
   timer=setTimeout(()=>{btn.classList.remove('done');
    btn.innerHTML=ICON.copy+'<span></span>';
    btn.querySelector('span').textContent=L.copy||'Copy answer'},1600)}};
 row.appendChild(btn);
 if(wrap.after)wrap.after(row);else chat.appendChild(row);
 return btn}
function userLine(m){"""

patch('app/assets/claude-chat.py', [
    # CSS after the 3.22 revbtn block
    ('.revbtn:disabled{opacity:.35}\n#promptwrap{padding:8px 12px 4px}',
     CSS + '\n#promptwrap{padding:8px 12px 4px}'),
    # labels ku/ar/en
    ("  running:'کاردەکات…'}",
     "  running:'کاردەکات…',copy:'کۆپیکردنی وەڵام',"
     "copied:'کۆپی کرا ✓'}"),
    ("  running:'يعمل…'}",
     "  running:'يعمل…',copy:'نسخ الرد',copied:'تم النسخ ✓'}"),
    ("  running:'Running…'}}[LANG]||{};",
     "  running:'Running…',copy:'Copy answer',"
     "copied:'Copied ✓'}}[LANG]||{};"),
    # ICON.copy
    (" chev:_svg('<path d=\"M6 9l6 6 6-6\"/>'),",
     " chev:_svg('<path d=\"M6 9l6 6 6-6\"/>'),\n"
     " copy:_svg('<rect x=\"9\" y=\"9\" width=\"12\" height=\"12\" "
     "rx=\"2\"/><path d=\"M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1\"/>'),"),
    # addCopyBtn before userLine (ICON is defined before userLine? no:
    # ICON is defined after userLine in source order, but addCopyBtn
    # only runs after full script load, so the const is ready.)
    (COPY_JS, ADD_COPY),
    # history answers get the button too
    ("  else line('asst','●','',fmt(m.text))});",
     "  else{const b=line('asst','●','',fmt(m.text));"
     "addCopyBtn(b._wrap,m.text)}});"),
    # streaming: finishSeg helper + calls
    (" let cur=null,acc='';\n"
     " const ensure=()=>{if(!cur){cur=line('asst streaming','●','')}return cur};",
     " let cur=null,acc='';\n"
     " const ensure=()=>{if(!cur){cur=line('asst streaming','●','')}return cur};\n"
     " const finishSeg=()=>{if(cur){cur.innerHTML=fmt(acc);"
     "if(cur._wrap){cur._wrap.classList.remove('streaming');"
     "addCopyBtn(cur._wrap,acc)}}};"),
    ("    else if(ev.t==='tool'){thinkDone();\n"
     "     toolBlock(ev.id,ev.name,ev.input);cur=null;acc=''}",
     "    else if(ev.t==='tool'){thinkDone();finishSeg();\n"
     "     toolBlock(ev.id,ev.name,ev.input);cur=null;acc=''}"),
    ("     toolDone(ev.id,ev.is_error);cur=null;acc=''}",
     "     toolDone(ev.id,ev.is_error);finishSeg();cur=null;acc=''}"),
    ("    else if(ev.t==='question'){thinkDone();\n"
     "     questionCard(ev.id,ev.questions,'oc');cur=null;acc=''}",
     "    else if(ev.t==='question'){thinkDone();finishSeg();\n"
     "     questionCard(ev.id,ev.questions,'oc');cur=null;acc=''}"),
    ("    else if(ev.t==='error'){thinkDone();line('err','●',ev.text)}",
     "    else if(ev.t==='error'){thinkDone();finishSeg();"
     "cur=null;acc='';line('err','●',ev.text)}"),
    ("  thinkDone();if(cur){cur.innerHTML=fmt(acc);"
     "if(cur._wrap)cur._wrap.classList.remove('streaming')}}",
     "  thinkDone();finishSeg()}"),
    (" catch(e){thinkDone();line('err','●','هەڵە: '+e)}",
     " catch(e){thinkDone();finishSeg();line('err','●','هەڵە: '+e)}"),
])

# ---------- MainActivity.java: native clipboard bridge ----------
patch('app/src/com/yusf/opencodelinux/MainActivity.java', [
    ('import android.webkit.WebChromeClient;',
     'import android.webkit.JavascriptInterface;\n'
     'import android.webkit.WebChromeClient;'),
    ('        claudeWebView.setWebChromeClient(new WebChromeClient());',
     '        // v3.33: copy-answer button bridge. The chat page copies\n'
     '        // ONLY the exact answer text through here (ClipboardManager\n'
     '        // is reliable on the phone; the WebView clipboard API on\n'
     '        // http://127.0.0.1 is not guaranteed).\n'
     '        claudeWebView.addJavascriptInterface(new Object() {\n'
     '            @JavascriptInterface\n'
     '            public void copy(String text) {\n'
     '                if (text == null) return;\n'
     '                ui.post(() -> {\n'
     '                    ClipboardManager cm = (ClipboardManager)\n'
     '                            getSystemService(CLIPBOARD_SERVICE);\n'
     '                    if (cm != null) cm.setPrimaryClip(\n'
     '                            android.content.ClipData.newPlainText(\n'
     '                                    "Cyber Yousf answer", text));\n'
     '                });\n'
     '            }\n'
     '        }, "CyberCopy");\n'
     '        claudeWebView.setWebChromeClient(new WebChromeClient());'),
])

# ---------- version ----------
patch('app/AndroidManifest.xml', [
    ('android:versionCode="53"', 'android:versionCode="54"'),
    ('android:versionName="3.32"', 'android:versionName="3.33"'),
])
patch('build.sh', [
    ('APK="$OUT/cyber-yousf-3.32.apk"', 'APK="$OUT/cyber-yousf-3.33.apk"'),
    ('zipfile.ZipFile("out/cyber-yousf-3.32.apk")',
     'zipfile.ZipFile("out/cyber-yousf-3.33.apk")'),
])

# ---------- README ----------
patch('README.md', [
    ('## v3.28 (2026-12-22) - scroll buttons',
     '## v3.33 (2026-12-22) - copy button under each Claude answer\n'
     '- Small neat pill under every completed AI answer in Claude Code\n'
     '  chat (terracotta/cream on warm charcoal, inline SVG copy icon,\n'
     '  label in the app language ku/ar/en): one tap copies ONLY the\n'
     '  exact answer text itself - line breaks and markdown as\n'
     '  written - never thinking, tool cards or UI labels. The label\n'
     '  briefly changes to "copied" in the app language. Works for\n'
     '  streamed answers (button appears when the answer segment\n'
     '  finishes) and restored/history answers. Copy goes through a\n'
     '  native CyberCopy bridge (ClipboardManager) with clipboard-API\n'
     '  and textarea fallbacks. Streaming, scroll buttons, sessions\n'
     '  and question cards unchanged.\n\n'
     '## v3.28 (2026-12-22) - scroll buttons'),
])

print('3.33 patch OK: versionCode 54, copy button, CyberCopy bridge')
