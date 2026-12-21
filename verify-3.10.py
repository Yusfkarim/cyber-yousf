import hashlib, io, subprocess, tarfile, zipfile
PROJ = "/data/muse-workspace/projects/opencode-linux-app"
BT = "/data/muse-workspace/tools/android-sdk/build-tools/35.0.0"
def signer(apk):
    out = subprocess.run([BT + "/apksigner", "verify", "--print-certs", apk],
                         capture_output=True, text=True).stdout
    for line in out.splitlines():
        if "SHA-256 digest" in line or "Signer #1 certificate DN" in line:
            print(apk.split("/")[-1], line.strip())
    return out
a = signer(PROJ + "/out/cyber-yousf-3.9.apk")
b = signer(PROJ + "/out/cyber-yousf-3.10.apk")
def digest(out):
    for line in out.splitlines():
        if "SHA-256 digest" in line:
            return line.split(":")[-1].strip()
print("signer same:", digest(a) == digest(b), digest(b))

def icon_md5s(apk):
    z = zipfile.ZipFile(apk)
    res = {}
    for n in z.namelist():
        if "ic_launcher" in n:
            res[n] = hashlib.md5(z.read(n)).hexdigest()
    return res
i39 = icon_md5s(PROJ + "/out/cyber-yousf-3.9.apk")
i310 = icon_md5s(PROJ + "/out/cyber-yousf-3.10.apk")
print("icons 3.9", i39)
print("icons 3.10", i310)
print("icon same:", i39 == i310 and len(i310) >= 5)

z = zipfile.ZipFile(PROJ + "/out/cyber-yousf-3.10.apk")
dex = z.read("classes.dex")
for needle in [b"loadWhenReady", b"onLocalWebError", b"onReceivedError",
               b"web-wait-", b"hardlink copy failed", b"3.10-1",
               b"OpenCode not started: agent mode is",
               b"Claude not started: agent mode is",
               "FCC Admin دەست پێ دەکات".encode("utf-8"),
               "سێرڤەرەکە وەڵامی نەدایەوە".encode("utf-8")]:
    print("dex contains", needle[:40], needle in dex)

asset = z.read("assets/claude-fcc.tar.gz")
print("asset in apk bytes", len(asset))
with tarfile.open(fileobj=io.BytesIO(asset), mode="r:gz") as tar:
    members = tar.getmembers()
    hard = [m.name for m in members if m.islnk()]
    by = {m.name: m for m in members}
    print("asset members", len(members), "hardlinks", len(hard))
    for n in ["opt/fcc/site-packages/pydantic_core.libs/libgcc_s-0bf60adc.so.1",
              "usr/lib/libgcc_s-0bf60adc.so.1",
              "usr/lib/libgcc_s-2d945d6c.so.1"]:
        m = by.get(n)
        print(n, bool(m), m.size if m else "-", m.isfile() if m else "-")
    marker = tar.extractfile("etc/cyber-claude-version").read().decode()
    print("marker in apk asset:", marker.strip())
    fcc = tar.extractfile("usr/local/bin/fcc-server").read().decode()
    print("fcc LD_LIBRARY_PATH in apk:", "LD_LIBRARY_PATH" in fcc
          and "pydantic_core.libs" in fcc)
badging = subprocess.run([BT + "/aapt2", "dump", "badging",
                          PROJ + "/out/cyber-yousf-3.10.apk"],
                         capture_output=True, text=True).stdout
for line in badging.splitlines():
    if line.startswith("package:") or "application-label" in line \
            or line.startswith("application:"):
        print(line)
print("VERIFY-3.10-DONE")
