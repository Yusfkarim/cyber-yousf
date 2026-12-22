#!/usr/bin/env python3
"""Stage clean 3.37 source, secret-scan, zip source + screenshots."""
import hashlib, io, os, re, shutil, zipfile

ROOT = "/data/muse-workspace/projects/opencode-linux-app"
STAGE = os.path.join(ROOT, "dist-src-3.37")
os.chdir(ROOT)
if os.path.isdir(STAGE):
    shutil.rmtree(STAGE)
os.makedirs(STAGE)


def copy(rel):
    dst = os.path.join(STAGE, rel)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(os.path.join(ROOT, rel), dst)


for f in ("README.md", "build.sh", "build_icon.py", "build_rootfs.py",
          "test-3.37.py", "patch-3.37.py", "patch-3.37b.py", "shot337.js",
          "app/AndroidManifest.xml"):
    if os.path.exists(f):
        copy(f)

for base in ("app/src", "app/res", "app/assets"):
    for dirpath, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for fn in files:
            if ".bak-" in fn or fn == "rootfs.tar.gz":
                continue
            copy(os.path.join(dirpath, fn))

# secret scan
bad = []
pat = re.compile(r"(BEGIN (RSA |EC )?PRIVATE KEY|sk-[A-Za-z0-9]{20,}|"
                 r"ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})")
listing = []
for dirpath, dirs, files in os.walk(STAGE):
    for fn in files:
        p = os.path.join(dirpath, fn)
        rel = os.path.relpath(p, STAGE)
        listing.append(rel)
        if fn.endswith((".jks", ".keystore", ".pem", ".key", ".apk")):
            bad.append(rel + " (key/binary file)")
        try:
            t = io.open(p, encoding="utf-8", errors="ignore").read()
            if pat.search(t):
                bad.append(rel + " (secret pattern)")
        except Exception:
            pass
print("source files:", len(listing))
for rel in sorted(listing):
    print(" ", rel)
print("secret scan bad:", bad)
assert not bad


def make_zip(src_dir, out_name, arc_prefix=""):
    out = os.path.join(ROOT, out_name)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for dirpath, dirs, files in os.walk(src_dir):
            for fn in sorted(files):
                p = os.path.join(dirpath, fn)
                z.write(p, arc_prefix + os.path.relpath(p, src_dir))
    data = open(out, "rb").read()
    print(out_name, len(data), hashlib.md5(data).hexdigest())
    return out


make_zip(STAGE, "cyber-yousf-3.37-source.zip", "cyber-yousf-3.37/")
make_zip(os.path.join(ROOT, "work/shots337"),
         "cyber-yousf-3.37-screenshots.zip", "shots337/")
print("DIST OK")
