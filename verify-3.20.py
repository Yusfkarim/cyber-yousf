import hashlib, zipfile
P = "/data/muse-workspace/projects/opencode-linux-app"
apk = P + "/out/cyber-yousf-3.20.apk"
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
print("chat matches source:", chat == src, len(chat))
for needle in (b"revbtn", b"stopside", b"thinkDelta", b"/revert",
               b"tool_output", b"write_file", b"v3.20", b"renderSlash", b"moveSlash",
               b"<svg", b"slashhead"):
    print(needle.decode(), needle in chat)
print("fonts embedded:", chat.count(b"data:font/woff2;base64,"))
z17 = zipfile.ZipFile(P + "/out/cyber-yousf-3.19.apk")
for n in sorted(names):
    if "ic_launcher" in n:
        same = z.read(n) == z17.read(n)
        print(n, z.getinfo(n).file_size, "icon same as 3.19:", same)
man = open(P + "/app/AndroidManifest.xml").read()
print("manifest 3.20/40:", 'versionName="3.20"' in man
      and 'versionCode="41"' in man)
print("ctl removed:", b"ctrlb" not in chat and b"slashb" not in chat)
