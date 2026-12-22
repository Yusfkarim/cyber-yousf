import pathlib
p = pathlib.Path("/data/muse-workspace/projects/opencode-linux-app/app/assets/claude-chat.py")
c = p.read_text()
old = "status.textContent='ئامادەیە ✓';kbEndTurn()}"
assert c.count(old) == 1, c.count(old)
new = "status.textContent=turnStopped?(L.stopped||'وەستێنرا'):'ئامادەیە ✓';kbEndTurn()}"
p.write_text(c.replace(old, new))
print("fix340b ok")
