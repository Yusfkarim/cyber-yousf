import subprocess,zipfile,hashlib
P="/data/muse-workspace/projects/opencode-linux-app"
APK=P+"/out/cyber-yousf-3.16.apk"
BT="/data/muse-workspace/tools/android-sdk/build-tools/35.0.0"
out=subprocess.run([BT+"/apksigner","verify","--verbose","--print-certs",APK],
                   capture_output=True,text=True)
print(out.stdout[:1500]); print(out.stderr[:500])
z=zipfile.ZipFile(APK)
names=z.namelist()
print("entries",len(names))
print("claude-fcc in apk:",any("claude-fcc" in n for n in names))
chat=z.read("assets/claude-chat.py")
print("chat asset md5",hashlib.md5(chat).hexdigest(),"bytes",len(chat))
src=open(P+"/app/assets/claude-chat.py","rb").read()
print("chat matches source:",chat==src)
for n in sorted(x for x in names if "ic_launcher" in x):
    info=z.getinfo(n); print(n,info.file_size)
print("rootfs",z.getinfo("assets/rootfs.tar.gz").file_size)
