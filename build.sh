#!/bin/bash
# Manual Android build: aapt2 + javac + d8 + zipalign + apksigner (no Gradle).
set -euo pipefail
cd "$(dirname "$0")"
export JAVA_HOME=/data/muse-workspace/tools/jdk17
export PATH="$JAVA_HOME/bin:$PATH"
SDK=/data/muse-workspace/tools/android-sdk
BT="$SDK/build-tools/35.0.0"
ANDROID_JAR="$SDK/platforms/android-34/android.jar"
OUT=out
mkdir -p "$OUT" app/assets/host app/res/mipmap-xxxhdpi
# v3.30: Claude/FCC bundle must NOT be inside the APK (downloaded
# resumably on first Claude enable); fail the build if it returns.
if [ -f app/assets/claude-fcc.tar.gz ]; then
  echo "ERROR: app/assets/claude-fcc.tar.gz present; bundle must stay out of the APK" >&2
  exit 1
fi

# PERMANENT ICON (owner-chosen 2026-12-16, Anonymous mask / green circuits):
# app/icon-source.png + app/res/mipmap-*/ic_launcher.png are the owner's icon.
# Keep it in EVERY version. NEVER remove, replace or regenerate it.
# build_icon.py only resizes app/icon-source.png into the mipmap densities.
python3 build_icon.py

# rootfs + host binaries (skips downloads already cached in work/)
if [ -f app/assets/rootfs.tar.gz ] && [ -f app/assets/host/proot ] && [ "${REBUILD_ROOTFS:-}" != "1" ]; then
  echo "rootfs.tar.gz exists, skipping rootfs rebuild (REBUILD_ROOTFS=1 to force)"
else
  python3 build_rootfs.py
fi

# v3.44: tor/privoxy/lyrebird bundle MUST be inside the APK
# (first-use apk download failed on the real phone in 3.43).
# Rebuild it with: python3 make-tor-bundle.py
if [ ! -f app/assets/tor-bundle.tar.gz ]; then
  echo "ERROR: app/assets/tor-bundle.tar.gz missing; run python3 make-tor-bundle.py" >&2
  exit 1
fi
ls -lh app/assets/tor-bundle.tar.gz

# native lib copy of proot (exec-allowed location as belt-and-braces)
mkdir -p "$OUT/jni/arm64-v8a"
cp app/assets/host/proot "$OUT/jni/arm64-v8a/libproot.so"

# resources
"$BT/aapt2" compile --dir app/res -o "$OUT/res.zip"
"$BT/aapt2" link -o "$OUT/unsigned.apk" -I "$ANDROID_JAR" \
  --manifest app/AndroidManifest.xml -A app/assets -0 gz \
  --min-sdk-version 24 --target-sdk-version 28 \
  "$OUT/res.zip"

# Shizuku API (dev.rikka.shizuku api+provider 13.1.5 from Maven Central)
mkdir -p work/shizuku
for a in api provider aidl shared; do
  if [ ! -f work/shizuku/$a/classes.jar ]; then
    curl -sL -o work/shizuku/$a.aar https://repo1.maven.org/maven2/dev/rikka/shizuku/$a/13.1.5/$a-13.1.5.aar
    mkdir -p work/shizuku/$a
    python3 -c "import zipfile; zipfile.ZipFile('work/shizuku/$a.aar').extractall('work/shizuku/$a')"
  fi
done
SHIZUKU_CP="work/shizuku/api/classes.jar:work/shizuku/provider/classes.jar:work/shizuku/aidl/classes.jar:work/shizuku/shared/classes.jar"

# java -> dex
mkdir -p "$OUT/classes" "$OUT/dex"
mkdir -p "$OUT/gen"
"$BT/aidl" --lang=java -Iapp/src -o"$OUT/gen" app/src/com/yusf/opencodelinux/IShizukuShell.aidl
find app/src "$OUT/gen" -name '*.java' > "$OUT/sources.txt"
javac -encoding UTF-8 -source 8 -target 8 -classpath "$ANDROID_JAR:$SHIZUKU_CP" -d "$OUT/classes" @"$OUT/sources.txt"
"$BT/d8" --release --min-api 24 --lib "$ANDROID_JAR" --output "$OUT/dex" \
  $(find "$OUT/classes" -name '*.class') work/shizuku/api/classes.jar work/shizuku/provider/classes.jar work/shizuku/aidl/classes.jar work/shizuku/shared/classes.jar

# add dex + native lib
python3 - <<'PY'
import zipfile
with zipfile.ZipFile("out/unsigned.apk", "a", zipfile.ZIP_DEFLATED) as z:
    z.write("out/dex/classes.dex", "classes.dex")
    z.write("out/jni/arm64-v8a/libproot.so", "lib/arm64-v8a/libproot.so")
print("dex+native added")
PY

"$BT/zipalign" -f -p 4 "$OUT/unsigned.apk" "$OUT/aligned.apk"

# debug signing key (installable sideload APK)
KS="$OUT/debug.keystore"
if [ ! -f "$KS" ]; then
  keytool -genkeypair -keystore "$KS" -storepass android -keypass android \
    -alias androiddebugkey -keyalg RSA -keysize 2048 -validity 10000 \
    -dname "CN=Android Debug,O=OpenCode Linux,C=US"
fi
APK="$OUT/cyber-yousf-3.44.apk"
"$BT/apksigner" sign --ks "$KS" --ks-pass pass:android --key-pass pass:android \
  --out "$APK" "$OUT/aligned.apk"

echo "=== verify ==="
"$BT/apksigner" verify --verbose "$APK" | head -8
"$BT/aapt2" dump badging "$APK" | head -60
echo "--- permissions ---"
"$BT/aapt2" dump permissions "$APK"
ls -lh "$APK"
sha256sum "$APK"
python3 - <<'PY'
import zipfile
z = zipfile.ZipFile("out/cyber-yousf-3.44.apk")
for i in z.infolist():
    print(i.filename, i.file_size, "stored" if i.compress_type == 0 else "deflated")
PY
cat work/versions.txt
