import pathlib, re
P=pathlib.Path('/data/muse-workspace/projects/opencode-linux-app')
def rep(path, old, new, cnt=1):
    p=P/path; s=p.read_text()
    assert old in s, (path, old[:90])
    p.write_text(s.replace(old,new,cnt))

rep('app/AndroidManifest.xml','android:versionCode="50"','android:versionCode="51"')
rep('app/AndroidManifest.xml','android:versionName="3.29"','android:versionName="3.30"')
rep('build.sh','cyber-yousf-3.29.apk','cyber-yousf-3.30.apk',2)
rep('build.sh','# v3.29:','# v3.30:')

f='app/assets/claude-chat.py'
# remove 3.29 system-prompt destructive rule
rep(f," DESTRUCTIVE PHONE ACTIONS (clear app data, uninstall, delete files, wipe): NEVER do them silently even in auto mode. First use the question tool to ask the user in their language, clearly stating what will be lost (e.g. clearing WhatsApp data loses chats unless backed up), with options to proceed or cancel. Only after they choose proceed, run it with confirm=1 on the phone bridge. Cache-only clear is safe and needs no confirmation. "," ")

# remove destructive warning injection in toolInput
p=P/f; s=p.read_text()
pat=re.compile(r" if\(/pm\\s\+\(clear\(\?!\\s\+--cache-only\)\|uninstall\)\|cmd\\s\+package\\s\+\(clear\|uninstall\)\|rm\\s\+-rf\\s\+\\\/\(sdcard\|storage\)/\.test\(tb\.raw\)\n    &&!tb\._dwarn\)\{tb\._dwarn=1;\n  const w=document\.createElement\('div'\);w\.className='dwarn';\n  w\.textContent=QL\.dwarn;tb\.detail\.prepend\(w\);\n  if\(tb\.body\._wrap\)tb\.body\._wrap\.classList\.add\('open'\)\}\n")
s2,n=pat.subn("",s)
assert n==1, n
p.write_text(s2)

# remove PhoneBridge shell guard
j='app/src/com/yusf/opencodelinux/PhoneBridge.java'
p=P/j; s=p.read_text()
start=s.index("                // 3.29: destructive phone actions")
end=s.index("                if (\"1\".equals(q.get(\"full\"))) {", start)
p.write_text(s[:start]+s[end:])

p=P/'README.md'; s=p.read_text()
p.write_text(s+"\n## 3.30\n- Removed the 3.29 destructive-action confirmation gate at owner request: raw phone shell commands (pm clear/uninstall, rm -rf sdcard) execute as before without confirm=1, and the question-first instruction was removed. Collapsed thinking, question/permission cards and language fixes kept.\n")
print("patched ok")
