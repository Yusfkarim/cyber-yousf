import hashlib, zipfile
P = "/data/muse-workspace/projects/opencode-linux-app"
apk = P + "/out/cyber-yousf-3.21.apk"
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
for needle in (b"revbtn", b"stopmode", b"thinkDelta", b"/revert",
               b"tool_output", b"write_file", b"v3.21", b"renderSlash",
               b"moveSlash", b"<svg", b"slashhead", b"claude-opus-4-5",
               b"claude-sonnet-4-5", b"claude-haiku-4-5", b"optgroup",
               b"revrow"):
    print(needle.decode(), needle in chat)
print("stopside absent:", b"stopside" not in chat)
print("stopbtn absent:", b"stopbtn" not in chat)
print("fonts embedded:", chat.count(b"data:font/woff2;base64,"))
z20 = zipfile.ZipFile(P + "/out/cyber-yousf-3.20.apk")
for n in sorted(names):
    if "ic_launcher" in n:
        print(n, z.getinfo(n).file_size,
              "icon same as 3.20:", z.read(n) == z20.read(n))
man = open(P + "/app/AndroidManifest.xml").read()
print("manifest 3.21/42:", 'versionName="3.21"' in man
      and 'versionCode="42"' in man)
print("ctl/slash button removed:",
      b"ctrlb" not in chat and b"slashb" not in chat)
