import io, os, shutil, tarfile, time
PROJ = "/data/muse-workspace/projects/opencode-linux-app"
stage = PROJ + "/work/claude39/stage"
asset = PROJ + "/app/assets/claude-fcc.tar.gz"
os.makedirs(PROJ + "/work/claude310", exist_ok=True)
bak = PROJ + "/work/claude310/claude-fcc-3.9.tar.gz"
if not os.path.exists(bak):
    shutil.copy2(asset, bak)
    print("backed up 3.9 asset", os.path.getsize(bak))

# 1) marker bump: forces re-extraction on phones with broken 3.9 install
marker = stage + "/etc/cyber-claude-version"
s = io.open(marker, encoding="utf-8").read()
print("marker before:", s.strip())
s = s.replace("3.9-1", "3.10-1")
assert "3.10-1" in s
io.open(marker, "w", encoding="utf-8").write(s)
print("marker after:", s.strip())

# 2) hashed libgcc copies in /usr/lib (musl default search path), regular files.
#    Root cause 3.9: pydantic_core.libs/libgcc_s-0bf60adc.so.1 was a tar
#    hardlink; Android extractor Os.link failed and fallback symlink target
#    was relative-wrong, so the lib was missing on the phone.
os.makedirs(stage + "/usr/lib", exist_ok=True)
copies = [
    ("opt/fcc/site-packages/fastar.libs/libgcc_s-0bf60adc.so.1",
     "usr/lib/libgcc_s-0bf60adc.so.1"),
    ("opt/fcc/site-packages/cryptography.libs/libgcc_s-2d945d6c.so.1",
     "usr/lib/libgcc_s-2d945d6c.so.1"),
]
for src, dst in copies:
    shutil.copy2(stage + "/" + src, stage + "/" + dst)
    os.chmod(stage + "/" + dst, 0o755)
    print("copied", dst, os.path.getsize(stage + "/" + dst))

# 3) fcc-server wrapper: LD_LIBRARY_PATH belt-and-braces
w = stage + "/usr/local/bin/fcc-server"
s = io.open(w, encoding="utf-8").read()
if "LD_LIBRARY_PATH" not in s:
    line = ('export LD_LIBRARY_PATH="/usr/lib'
            ':/opt/fcc/site-packages/pydantic_core.libs'
            ':/opt/fcc/site-packages/cryptography.libs'
            ':/opt/fcc/site-packages/tiktoken.libs'
            ':/opt/fcc/site-packages/jiter.libs'
            ':/opt/fcc/site-packages/rpds_py.libs'
            ':/opt/fcc/site-packages/watchfiles.libs'
            ':/opt/fcc/site-packages/fastar.libs'
            ':/opt/fcc/site-packages/rignore.libs'
            '${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"\n')
    anchor = "export PYTHONPATH=/opt/fcc/src:/opt/fcc/site-packages\n"
    assert anchor in s
    s = s.replace(anchor, anchor + line, 1)
    io.open(w, "w", encoding="utf-8").write(s)
    print("fcc-server LD_LIBRARY_PATH added")
else:
    print("fcc-server LD_LIBRARY_PATH already present")

# 4) rebuild asset: every regular file stored as REGTYPE (no hardlinks),
#    symlinks kept as symlinks, dirs skipped (extractor mkdirs parents).
tmp = asset + ".new"
t0 = time.time()
nreg = nlnk = nsym = 0
with tarfile.open(tmp, "w:gz", compresslevel=6, dereference=False) as tar:
    for root, dirs, files in os.walk(stage):
        dirs.sort()
        for name in sorted(dirs + files):
            p = os.path.join(root, name)
            arc = os.path.relpath(p, stage)
            if os.path.isdir(p) and not os.path.islink(p):
                continue
            if os.path.islink(p):
                tar.add(p, arcname=arc, recursive=False)
                nsym += 1
            elif os.path.isfile(p):
                ti = tar.gettarinfo(p, arcname=arc)
                if ti.type == tarfile.LNKTYPE:
                    nlnk += 1
                ti.type = tarfile.REGTYPE
                ti.linkname = ""
                ti.size = os.path.getsize(p)
                with open(p, "rb") as fh:
                    tar.addfile(ti, fh)
                nreg += 1
            else:
                tar.add(p, arcname=arc, recursive=False)
os.replace(tmp, asset)
print("asset", asset, os.path.getsize(asset), "seconds", round(time.time() - t0))
print("regular", nreg, "hardlinks-forced-regular", nlnk, "symlinks", nsym)

# 5) verify new asset
with tarfile.open(asset, "r:gz") as tar:
    members = tar.getmembers()
hard = [m.name for m in members if m.islnk()]
print("members", len(members), "hardlink members", len(hard), hard[:5])
by = {m.name: m for m in members}
for n in ["opt/claude-code/claude", "usr/local/bin/fcc-server",
          "usr/local/bin/claude-fcc", "usr/local/bin/ttyd",
          "usr/local/bin/cyber-claude-term",
          "opt/python3.14/bin/python3.14", "etc/cyber-claude-version",
          "opt/fcc/site-packages/pydantic_core.libs/libgcc_s-0bf60adc.so.1",
          "opt/fcc/site-packages/jiter.libs/libgcc_s-0bf60adc.so.1",
          "opt/fcc/site-packages/rpds_py.libs/libgcc_s-0bf60adc.so.1",
          "opt/fcc/site-packages/watchfiles.libs/libgcc_s-0bf60adc.so.1",
          "usr/lib/libgcc_s-0bf60adc.so.1",
          "usr/lib/libgcc_s-2d945d6c.so.1"]:
    m = by.get(n)
    print(n, bool(m), m.size if m else "-", "reg" if m and m.isfile() else (m.type if m else "-"))
    assert m and m.isfile() and m.size > 0, n
assert not hard, hard
bad = [m.name for m in members if m.name.endswith(".db")
       or m.name.endswith("/.env") or ".fcc/" in m.name]
print("bad members", bad[:10], len(bad))
assert not bad
print("FIX-BUNDLE-3.10-OK")
