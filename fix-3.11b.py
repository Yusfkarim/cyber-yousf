import io, os, glob
PROJ = "/data/muse-workspace/projects/opencode-linux-app"
STAGE = PROJ + "/work/claude39/stage"
# 1) FCC model visibility: allow Jarvis custom provider models in picker
p = STAGE + "/opt/fcc/src/free_claude_code/api/model_catalog.py"
s = io.open(p, encoding="utf-8").read()
anchor = '_CLAUDE_VISIBLE_CUSTOM = {\n'
assert anchor in s
entry = ('    "custom_f4587627528b74aadd244568de39da96": {\n'
         '        "gpt-6.1-sol",\n        "gpt-6-astra",\n'
         '        "gpt-6.3-astra",\n    },\n')
if "custom_f4587627528b74aadd244568de39da96" not in s:
    s = s.replace(anchor, anchor + entry, 1)
    io.open(p, "w", encoding="utf-8", newline="\n").write(s)
    print("model_catalog visibility patched")
else:
    print("model_catalog already patched")
# remove stale precompiled pyc for patched module (unchecked-hash would win)
for f in glob.glob(STAGE + "/opt/fcc/src/free_claude_code/api/__pycache__/model_catalog*.pyc"):
    os.remove(f); print("removed stale pyc", f)
# 2) claude-fcc: FCC port env override (default 8082 as on phone)
p2 = STAGE + "/usr/local/bin/claude-fcc"
s = io.open(p2, encoding="utf-8").read()
s = s.replace('export ANTHROPIC_BASE_URL=http://127.0.0.1:8082',
              'FCC_PORT="${FCC_PORT:-8082}"\nexport ANTHROPIC_BASE_URL=http://127.0.0.1:$FCC_PORT')
s = s.replace('http://127.0.0.1:8082/v1/models', 'http://127.0.0.1:$FCC_PORT/v1/models')
s = s.replace('(127.0.0.1:8082)', '(127.0.0.1:$FCC_PORT)')
io.open(p2, "w", encoding="utf-8", newline="\n").write(s)
os.chmod(p2, 0o755)
print("claude-fcc FCC_PORT override")
# 3) cyber-claude-term: port env override (default 4099 as on phone)
p3 = STAGE + "/usr/local/bin/cyber-claude-term"
s = io.open(p3, encoding="utf-8").read()
s = s.replace('-p 4099', '-p "${CYBER_TERM_PORT:-4099}"')
io.open(p3, "w", encoding="utf-8", newline="\n").write(s)
os.chmod(p3, 0o755)
print("cyber-claude-term port override")
print("FIX-3.11B-OK")
