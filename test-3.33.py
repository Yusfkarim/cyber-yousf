#!/usr/bin/env python3
"""Cyber Yousf 3.33 tests: copy button under each Claude answer.

Source/invariant checks here; the functional proof (exact copied
text, thinking/tool excluded, ku/ar/en labels, streaming intact,
412px screenshots) is shot333.js on the build host.
Run in the project root: python3 test-3.33.py
"""
import pathlib

P = pathlib.Path('/data/muse-workspace/projects/opencode-linux-app')
if not (P / 'app').exists():
    P = pathlib.Path(__file__).resolve().parent
fails = []


def chk(name, cond):
    print(('PASS' if cond else 'FAIL'), name)
    if not cond:
        fails.append(name)


chat = (P / 'app/assets/claude-chat.py').read_text(encoding='utf-8')
main = (P / 'app/src/com/yusf/opencodelinux/MainActivity.java').read_text(
    encoding='utf-8')
manifest = (P / 'app/AndroidManifest.xml').read_text(encoding='utf-8')
build = (P / 'build.sh').read_text(encoding='utf-8')

# ---- version / icon / invariants ----
chk('versionCode 54', 'android:versionCode="54"' in manifest)
chk('versionName 3.33', 'android:versionName="3.33"' in manifest)
chk('permanent icon in manifest', '@mipmap/ic_launcher' in manifest)
chk('build apk name 3.33', 'cyber-yousf-3.33.apk' in build
    and 'cyber-yousf-3.32.apk' not in build)
chk('no destructive gate re-added',
    'DESTRUCTIVE PHONE ACTIONS' not in main)

# ---- copy button wiring ----
chk('addCopyBtn defined', 'function addCopyBtn(wrap,text)' in chat)
chk('copy CSS', '.copyrow{' in chat and '.copybtn{' in chat)
chk('copy SVG icon', "copy:_svg('<rect x=\"9\"" in chat)
chk('ku label', "copy:'کۆپیکردنی وەڵام'" in chat
    and "copied:'کۆپی کرا ✓'" in chat)
chk('ar label', "copy:'نسخ الرد'" in chat
    and "copied:'تم النسخ ✓'" in chat)
chk('en label', "copy:'Copy answer'" in chat
    and "copied:'Copied ✓'" in chat)
chk('native bridge first', 'window.CyberCopy' in chat)
chk('clipboard API fallback', 'navigator.clipboard.writeText(t)' in chat)
chk('textarea fallback', "document.execCommand('copy')" in chat)
chk('copies exact raw text var', 'const t=String(text)' in chat)
chk('history answers get button',
    'addCopyBtn(b._wrap,m.text)' in chat)
chk('streaming finishSeg attaches exact acc',
    'addCopyBtn(cur._wrap,acc)' in chat)
chk('finishSeg on tool/question/error/end',
    chat.count('finishSeg()') >= 6)
chk('empty answers get no button',
    "!String(text).trim()" in chat)
chk('one button per answer', 'wrap._copyDone' in chat)

# ---- native bridge ----
chk('CyberCopy bridge registered',
    'addJavascriptInterface' in main and '"CyberCopy"' in main)
chk('bridge uses ClipboardManager',
    'Cyber Yousf answer' in main and 'setPrimaryClip' in main)
chk('JavascriptInterface import',
    'import android.webkit.JavascriptInterface;' in main)

# ---- previous features untouched (spot checks) ----
chk('scroll buttons kept', 'scrollbtns' in chat and 'scrollup' in chat)
chk('question cards kept', 'function questionCard' in chat)
chk('permission cards kept', 'function permissionCard' in chat)
chk('collapsed thinking kept', 'function thinkDelta' in chat
    and 'function thinkDone' in chat)
chk('session handoff kept', 'rollover' in chat)
chk('MCP kept', '/phone/mcp' in
    (P / 'app/src/com/yusf/opencodelinux/PhoneBridge.java').read_text(
        encoding='utf-8'))

print('FAILS:', fails)
raise SystemExit(1 if fails else 0)
