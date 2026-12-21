import os, tarfile, time
PROJ = "/data/muse-workspace/projects/opencode-linux-app"
stage = PROJ + "/work/claude39/stage"
out = PROJ + "/app/assets/claude-fcc.tar.gz"
tmp = out + ".new"
t0 = time.time()
with tarfile.open(tmp, "w:gz", compresslevel=6, dereference=False) as tar:
    for root, dirs, files in os.walk(stage):
        dirs.sort()
        for name in sorted(dirs + files):
            p = os.path.join(root, name)
            arc = os.path.relpath(p, stage)
            if os.path.isdir(p) and not os.path.islink(p):
                continue
            tar.add(p, arcname=arc, recursive=False)
os.replace(tmp, out)
print("asset", out, os.path.getsize(out), "seconds", round(time.time() - t0))
with tarfile.open(out, "r:gz") as tar:
    names = tar.getnames()
print("members", len(names))
for n in ["opt/claude-code/claude", "usr/local/bin/fcc-server",
          "usr/local/bin/claude-fcc", "usr/local/bin/ttyd",
          "opt/python3.14/bin/python3.14", "etc/cyber-claude-version"]:
    print(n, n in names)
bad = [n for n in names if n.endswith(".db") or n.endswith("/.env") or ".fcc/" in n]
print("bad members", bad[:10], len(bad))
