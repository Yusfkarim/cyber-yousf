#!/usr/bin/env python3
import re, sys
ROOT = "/data/muse-workspace/projects/opencode-linux-app"
new = open(ROOT + "/app/src/com/yusf/opencodelinux/MainActivity.java", encoding="utf-8").read()
old = open(ROOT + "/app/src/com/yusf/opencodelinux/MainActivity.java.bak-2.1", encoding="utf-8").read()

def dec(s):
    return re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), s)
nd, od = dec(new), dec(old)
fails = []
def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond: fails.append(name)

# permission actions: old accessButtons actions must all exist in new
old_actions = re.findall(r'\{"[^"]*",\s*"([a-z0-9-]+)"\}', od)
new_actions = re.findall(r'\{"[^"]*",\s*"([a-z0-9-]+)"\}', nd)
# perms primary is styledButton accessAction("perms")
new_actions_all = new_actions + re.findall(r'accessAction\("([a-z0-9-]+)"\)', nd)
print("old actions", len(old_actions), old_actions)
print("new actions", len(new_actions_all))
check("all old permission actions kept", set(old_actions) <= set(new_actions_all))
check("27 permission actions", len(set(old_actions)) == 27)

for bad in ["پرۆکسی فری بهێنە", "پرۆکسی بکوژێنەوە", "پرۆکسی دابنێ",
            "IPـی گشتی پیشان", "IPـی جێگیری", "Gateway", "DNS،",
            "هەوڵی MAC", "IPـی گریمانەیی هەڕەمەکی",
            "ناسنامەی گریمانەیی ڕێکبخەرەوە", "proxy-fetch",
            "socks5://host", "192.168.1.50"]:
    check("removed UI: " + bad, bad not in nd)

for good in ["ناونیشانی MAC", "MACـی ئێستا", "MACـی هەڕەمەکی", "دابنێ",
             "کلیلەکانی Jarvis", "کلیلە پاشەکەوتکراوەکان",
             "مۆڵەتەکان", "هەموو مۆڵەتەکان بدە", "Shizuku",
             "ڕێکخستنە تایبەتەکان", "مۆڵەت بە جۆر", "دۆخ",
             "دەستگەیشتن", "مۆدێلەکانی Jarvis نوێ بکەرەوە"]:
    check("kept UI: " + good, good in nd)

check("proxy cleared on start", 'writeNetidConfig(cfg[0], cfg[1], "")' in new)
check("applyMac clears proxy", 'writeNetidConfig(c[0], m, "")' in new)
check("opencode direct no proxychains launch",
      "proxychains4 -q opencode" not in new and "-u CYBER_PROXY" in new)
check("proot env no proxy put", 'env.put("CYBER_PROXY"' not in new
      and 'env.put("http_proxy"' not in new)
check("jarvis adapter direct kept", "127.0.0.1:4098" in new
      and "jarvis-adapter" in new)
check("auto-accept kept", '"permission"' in new or "permission" in new)
check("tab single line autosize", "setSingleLine(true)" in new
      and "setAutoSizeTextTypeUniformWithConfiguration" in new)
check("cards rounded", "accessCard" in new and "roundedBg" in new)
man = open(ROOT + "/app/AndroidManifest.xml", encoding="utf-8").read()
check("manifest 2.2/13", 'versionName="2.2"' in man and 'versionCode="13"' in man)
sh = open(ROOT + "/app/assets/cyber-netid.sh", encoding="utf-8").read()
check("shell proxy unset", "unset CYBER_PROXY" in sh and "export http_proxy" not in sh)
print("RESULT", "FAIL " + str(fails) if fails else "ALL PASS")
sys.exit(1 if fails else 0)
