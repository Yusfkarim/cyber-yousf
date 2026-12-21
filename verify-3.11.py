import hashlib, io, os, subprocess, tarfile, zipfile
PROJ = "/data/muse-workspace/projects/opencode-linux-app"
BT = "/data/muse-workspace/tools/android-sdk/build-tools/35.0.0"
def signer(apk):
    r = subprocess.run([BT + "/apksigner", "verify", "--print-certs", apk],
                       capture_output=True, text=True)
    print(apk.split("/")[-1], "verify rc", r.returncode)
    for line in r.stdout.splitlines():
        if "SHA-256 digest" in line or "certificate DN" in line:
            print(" ", line.strip())
    return r.stdout
a = signer(PROJ + "/out/cyber-yousf-3.10.apk")
b = signer(PROJ + "/out/cyber-yousf-3.11.apk")
def digest(out):
    for line in out.splitlines():
        if "SHA-256 digest" in line:
            return line.split(":")[-1].strip()
print("signer same as 3.10:", digest(a) == digest(b))
def icon_md5s(apk):
    z = zipfile.ZipFile(apk); res = {}
    for n in z.namelist():
        if "ic_launcher" in n:
            res[n] = hashlib.md5(z.read(n)).hexdigest()
    return res
i10 = icon_md5s(PROJ + "/out/cyber-yousf-3.10.apk")
i11 = icon_md5s(PROJ + "/out/cyber-yousf-3.11.apk")
print("icon same as 3.10:", i10 == i11, len(i11))
apk = PROJ + "/out/cyber-yousf-3.11.apk"
print("apk bytes", os.path.getsize(apk))
h = hashlib.md5()
with open(apk, "rb") as fh:
    for chunk in iter(lambda: fh.read(1 << 20), b""): h.update(chunk)
print("apk md5", h.hexdigest())
z = zipfile.ZipFile(apk)
dex = z.read("classes.dex")
for needle in [b"startFccSupervisor", b"ensureFccJarvisConfig",
               b"fcc-supervisor", b"3.11-1", b"openai_responses",
               b"jarvisai.to", b"gpt-6.1-sol"]:
    print("dex contains", needle, needle in dex)
asset = z.read("assets/claude-fcc.tar.gz")
print("asset in apk bytes", len(asset))
with tarfile.open(fileobj=io.BytesIO(asset), mode="r:gz") as tar:
    members = tar.getmembers()
    hard = [m.name for m in members if m.islnk()]
    pyc = [m.name for m in members if m.name.endswith(".pyc")]
    print("asset members", len(members), "hardlinks", len(hard), "pyc", len(pyc))
    marker = tar.extractfile("etc/cyber-claude-version").read().decode()
    print("marker in apk:", marker.strip())
    cf = tar.extractfile("usr/local/bin/claude-fcc").read().decode()
    print("claude-fcc waits in apk:", "Waiting for FCC" in cf)
    idx = tar.extractfile("usr/local/share/cyber/ttyd-index.html").read().decode()
    print("ttyd index font in apk:", "Noto Naskh Arabic" in idx)
    names = [m.name for m in members]
    print("no env/db in asset:", not [n for n in names if n.endswith("/.env") or "/.fcc/" in n])
badging = subprocess.run([BT + "/aapt2", "dump", "badging", apk],
                         capture_output=True, text=True).stdout
for line in badging.splitlines():
    if line.startswith("package:") or "application-label" in line:
        print(line)
print("VERIFY-3.11-DONE")
