import hashlib, zipfile
P = "/data/muse-workspace/projects/opencode-linux-app"
apk = P + "/out/cyber-yousf-3.22.apk"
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
for needle in (b"v3.22", b"tdetail", b"tchev", b"tlive", b"cleanToolInput",
               b"kbBlur", b"kbEndTurn", b"#term{font-size:17px",
               b"revbtn", b"stopmode", b"renderSlash", b"optgroup"):
    print(needle.decode(), needle in chat)
print("no focus():", b".focus()" not in chat)
print("no ayai optgroup:", b"['ayai','AYAI']" not in chat)
print("no AYAI_MODELS:", b"AYAI_MODELS" not in chat)
print("fonts embedded:", chat.count(b"data:font/woff2;base64,"))
z21 = zipfile.ZipFile(P + "/out/cyber-yousf-3.21.apk")
for n in sorted(names):
    if "ic_launcher" in n:
        print(n, z.getinfo(n).file_size,
              "icon same as 3.21:", z.read(n) == z21.read(n))
man = open(P + "/app/AndroidManifest.xml").read()
print("manifest 3.22/43:", 'versionName="3.22"' in man
      and 'versionCode="43"' in man)
print("keyboard stateAlwaysHidden:",
      "stateAlwaysHidden|adjustResize" in man)
