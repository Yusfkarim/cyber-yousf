import hashlib, os, zipfile
P = "/data/muse-workspace/projects/opencode-linux-app"
apk = P + "/out/cyber-yousf-3.17.apk"
data = open(apk, "rb").read()
print("apk bytes", len(data))
print("apk md5", hashlib.md5(data).hexdigest())
print("apk sha256", hashlib.sha256(data).hexdigest())
z = zipfile.ZipFile(apk)
names = z.namelist()
print("entries", len(names))
print("claude-fcc in apk:", any("claude-fcc" in n for n in names))
chat = z.read("assets/claude-chat.py")
src = open(P + "/app/assets/claude-chat.py", "rb").read()
print("chat asset md5", hashlib.md5(chat).hexdigest(), "bytes", len(chat))
print("chat matches source:", chat == src)
print("fonts embedded:", chat.count(b"data:font/woff2;base64,"))
print("provider ui:", b"provpanel" in chat, b"test-all" in chat)
for n in sorted(names):
    if "ic_launcher" in n or n.endswith("rootfs.tar.gz"):
        print(n, z.getinfo(n).file_size)
man = open(P + "/app/AndroidManifest.xml").read()
print("manifest 3.17/38:", 'versionName="3.17"' in man
      and 'versionCode="38"' in man)
