#!/usr/bin/env python3
"""apk-audit - Android APK static security audit (Cyber Yousf v3.22).

Authorized research only: your own apps or apps you have written
permission to test. Stdlib only, works offline in proot/Alpine.
Usage: apk-audit app.apk [--out report.md]
Checks: package/files, native libs, dex count, manifest strings
(permissions, exported hints, debuggable/allowBackup/cleartext),
hardcoded-secret patterns (redacted), network endpoints, crypto /
WebView / storage API hints, signer files. Pair with jadx/apktool/
androguard/apkleaks (install-re-tools) + MT Manager MCP for depth.
"""
import hashlib, os, re, sys, zipfile
from collections import Counter

SECRET_PATTERNS = [
    ("aws-access-key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("google-api-key", re.compile(r"AIza[0-9A-Za-z_\-]{35}")),
    ("firebase-url", re.compile(r"https://[a-z0-9\-]+\.firebaseio\.com")),
    ("private-key", re.compile(r"-----BEGIN (?:RSA |EC )?PRIVATE KEY-----")),
    ("jwt", re.compile(r"eyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}")),
    ("generic-secret", re.compile(
        r"(?i)(api[_-]?key|secret|password|passwd|access[_-]?token)"
        r"\s*[:=]\s*[\"']([^\"'\s]{8,})[\"']")),
    ("bearer", re.compile(r"(?i)bearer\s+[A-Za-z0-9_\-\.]{20,}")),
]
URL_RE = re.compile(r"https?://[A-Za-z0-9\-\._~:/?#\[\]@!$&'()*+,;=%]+")
PERM_RE = re.compile(r"android\.permission\.[A-Z_]+")
DANGEROUS = {
    "android.permission.READ_SMS", "android.permission.SEND_SMS",
    "android.permission.READ_CONTACTS", "android.permission.CALL_PHONE",
    "android.permission.RECORD_AUDIO", "android.permission.CAMERA",
    "android.permission.ACCESS_FINE_LOCATION",
    "android.permission.READ_CALL_LOG",
    "android.permission.MANAGE_EXTERNAL_STORAGE",
    "android.permission.REQUEST_INSTALL_PACKAGES",
    "android.permission.SYSTEM_ALERT_WINDOW",
    "android.permission.BIND_ACCESSIBILITY_SERVICE",
    "android.permission.QUERY_ALL_PACKAGES",
}
HINTS = [
    ("WebView JS bridge", re.compile(r"addJavascriptInterface")),
    ("WebView file access", re.compile(r"setAllowFileAccess|setAllowUniversalAccessFromFileURLs")),
    ("cleartext traffic", re.compile(r"usesCleartextTraffic|http://")),
    ("weak crypto DES/MD5/SHA1", re.compile(r"\bDES\b|MD5|SHA-?1|ECB")),
    ("hardcoded crypto key hint", re.compile(r"SecretKeySpec|IvParameterSpec")),
    ("TLS trust-all hint", re.compile(r"TrustManager|X509TrustManager|HostnameVerifier|ALLOW_ALL")),
    ("cert pinning hint", re.compile(r"CertificatePinner|pinning|sha256/")),
    ("root detection hint", re.compile(r"RootBeer|isRooted|/system/bin/su|magisk", re.I)),
    ("dynamic code load", re.compile(r"DexClassLoader|PathClassLoader|loadDex")),
    ("native load", re.compile(r"System\.loadLibrary|loadLibrary")),
    ("shared prefs storage", re.compile(r"SharedPreferences|getSharedPreferences")),
    ("sqlite storage", re.compile(r"SQLiteDatabase|RoomDatabase")),
    ("exported component hint", re.compile(r"exported|android\.intent\.action\.")),
    ("deep link hint", re.compile(r"VIEW|BROWSABLE|deep.?link", re.I)),
    ("frida/hook hint", re.compile(r"frida|xposed|substrate", re.I)),
]

def strings(data, minlen=4):
    out, cur = [], []
    for b in data:
        if 32 <= b < 127:
            cur.append(chr(b))
        else:
            if len(cur) >= minlen:
                out.append("".join(cur))
            cur = []
    if len(cur) >= minlen:
        out.append("".join(cur))
    # UTF-16LE strings (manifest string pool)
    try:
        text = data.decode("utf-16-le", errors="ignore")
        for m in re.finditer(r"[\x20-\x7e]{4,}", text):
            out.append(m.group(0))
    except Exception:
        pass
    return out

def redact(s):
    return s[:4] + "…REDACTED…" + s[-2:] if len(s) > 8 else "…REDACTED…"

def audit(path):
    data = open(path, "rb").read()
    z = zipfile.ZipFile(path)
    names = z.namelist()
    lines = []
    add = lines.append
    add("# APK security audit — %s" % os.path.basename(path))
    add("")
    add("Authorized research only (own/authorized apps). Static triage; "
        "confirm every finding in decompiled code (jadx/apktool/MT MCP).")
    add("")
    add("- size: %d bytes" % len(data))
    add("- sha256: %s" % hashlib.sha256(data).hexdigest())
    add("- entries: %d" % len(names))
    dex = [n for n in names if re.match(r"classes\d*\.dex$", n)]
    libs = [n for n in names if n.startswith("lib/") and n.endswith(".so")]
    add("- dex files: %s" % (", ".join(dex) or "none"))
    add("- native libs (%d): %s" % (len(libs), ", ".join(libs[:20])))
    add("- signer files: %s" % (", ".join(
        n for n in names if n.startswith("META-INF/")
        and n.rsplit(".", 1)[-1].upper() in ("RSA", "DSA", "EC", "SF"))
        or "none found (v2/v3 signing block may still exist)"))
    add("- assets: %d, res entries: %d" % (
        sum(1 for n in names if n.startswith("assets/")),
        sum(1 for n in names if n.startswith("res/"))))

    all_strings = []
    manifest_strings = []
    for n in names:
        if n.endswith((".dex", ".xml", ".arsc", ".json", ".txt",
                       ".properties", ".js")) or n == "AndroidManifest.xml":
            try:
                blob = z.read(n)
            except Exception:
                continue
            if len(blob) > 30_000_000:
                blob = blob[:30_000_000]
            ss = strings(blob)
            all_strings.extend(ss)
            if n == "AndroidManifest.xml":
                manifest_strings = ss
    text = "\n".join(all_strings)
    mtext = "\n".join(manifest_strings)

    perms = sorted(set(PERM_RE.findall(mtext or text)))
    add("")
    add("## Permissions (%d)" % len(perms))
    for p in perms:
        add("- %s%s" % (p, "  **[dangerous/sensitive]**" if p in DANGEROUS else ""))
    if not perms:
        add("- none extracted (parse with androguard/apktool for exact list)")

    add("")
    add("## Manifest flags (string hints, verify in decoded manifest)")
    for flag in ("debuggable", "allowBackup", "usesCleartextTraffic",
                 "exported", "networkSecurityConfig", "requestLegacyExternalStorage"):
        add("- %s: %s" % (flag, "present" if flag in mtext else "not seen"))

    add("")
    add("## Hardcoded secret patterns (redacted)")
    found = 0
    for name, rx in SECRET_PATTERNS:
        for m in rx.finditer(text):
            found += 1
            if found <= 40:
                add("- [%s] %s" % (name, redact(m.group(0))))
    if not found:
        add("- none matched (still run apkleaks/gitleaks on decompiled output)")

    urls = sorted(set(u.rstrip(".,);\"'") for u in URL_RE.findall(text)))
    hosts = Counter(re.sub(r"^https?://([^/]+).*$", r"\1", u) for u in urls)
    add("")
    add("## Network endpoints (%d urls, %d hosts)" % (len(urls), len(hosts)))
    for host, count in hosts.most_common(30):
        add("- %s (%d)" % (host, count))
    http_urls = [u for u in urls if u.startswith("http://")]
    add("- cleartext http urls: %d" % len(http_urls))
    for u in http_urls[:15]:
        add("  - %s" % u[:160])

    add("")
    add("## Code hints (verify in jadx decompile)")
    for name, rx in HINTS:
        n = len(rx.findall(text))
        if n:
            add("- %s: %d" % (name, n))

    add("")
    add("## Next steps (workflow)")
    add("1. jadx -d out-jadx app.apk  (Java/Kotlin decompile, search secrets/endpoints)")
    add("2. apktool d app.apk -o out-apktool  (manifest/resources/smali, exported components)")
    add("3. androguard analyze / apkleaks -f app.apk  (scripted checks + secrets)")
    add("4. MT Manager MCP mt_apk_* on the phone for inspect/edit/repack of your own app")
    add("5. Dynamic (authorized device/app only): frida/objection, logcat, proxy TLS check")
    add("6. Report: finding, evidence (file/class), impact, fix, retest.")
    return "\n".join(lines) + "\n"

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        sys.exit(2)
    report = audit(args[0])
    out = None
    if "--out" in sys.argv:
        out = sys.argv[sys.argv.index("--out") + 1]
    if out:
        open(out, "w", encoding="utf-8").write(report)
        print("wrote", out)
    print(report)
