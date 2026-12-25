#!/usr/bin/env python3
"""3.50 Ultron Pilot inside OpenCode + Claude chats only."""
import pathlib, subprocess, sys, tempfile, os
ROOT = pathlib.Path(__file__).parent
fails = []
def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond: fails.append(name)

man = (ROOT/"app/AndroidManifest.xml").read_text(encoding="utf-8")
check("version 3.50/72", 'versionName="3.50"' in man and 'versionCode="72"' in man)
ma = (ROOT/"app/src/com/yusf/opencodelinux/MainActivity.java").read_text(encoding="utf-8")
pb = (ROOT/"app/src/com/yusf/opencodelinux/PhoneBridge.java").read_text(encoding="utf-8")
svc = (ROOT/"app/src/com/yusf/opencodelinux/PhoneAccessibilityService.java").read_text(encoding="utf-8")
pl = (ROOT/"app/src/com/yusf/opencodelinux/PilotLogic.java").read_text(encoding="utf-8")
cc = (ROOT/"app/assets/claude-chat.py").read_text(encoding="utf-8")

check("access panel call removed", "buildPilotCard(accessCol);" not in ma)
check("header pilot toggle+orb", "togglePilotChat" in ma and "pilotOrbView" in ma)
check("prompt sync only pilot mode", "syncPilotPromptFiles" in ma
      and "cyber-pilot-start" in ma and "pilotChatOn()" in ma)
check("accessibility deep link ku dialog", "ACTION_ACCESSIBILITY_SETTINGS" in ma)
tools = ["pilot_snapshot","pilot_tap","pilot_scroll","pilot_type",
         "pilot_open_app","pilot_back","pilot_home","pilot_wait",
         "pilot_status","pilot_stop","pilot_resume","pilot_done",
         "pilot_instant","camera_capture","memory_remember",
         "memory_recall","memory_delete","routines_list",
         "routines_create","routines_run","routines_delete",
         "weather","news","web_search"]
for t in tools:
    check("tool "+t, ('mcpTool("'+t+'"') in pb)
check("safety confirm gate", "CONFIRM_REQUIRED" in pb and "confirmed" in pb)
check("sensitive refusal", "REFUSED sensitive-app" in pb)
check("secret type refusal", "REFUSED secret-field" in pb)
check("secret memory refusal", "REFUSED secret-memory" in pb)
check("pilot gate off msg", "FAIL pilot-off" in pb)
check("stop overlay", "showPilotStop" in svc and "STOP" in svc)
check("pilot state orb states", "pilotState" in svc and "pilotState" in ma)
check("claude /pilot trigger", '"/pilot"' in cc and '"/ultron"' in cc)
check("claude stop stops pilot", "/phone/pilot/stop" in cc)
check("claude orb+status", "pilot-orb" in cc and "/pilot/status" in cc)
check("claude voice/tts", "SpeechRecognition" in cc and "speechSynthesis" in cc)
check("claude instant local", "pilot_instant_do" in cc)
check("no tor assets", not (ROOT/"app/assets/tor-bundle.tar.gz").exists()
      and not (ROOT/"app/assets/ip-changer.py").exists())
check("prompt fidelity", all(k in pl for k in
      ["pilot_snapshot","CONFIRM_REQUIRED","VERIFY","Max 25 steps",
       "banking","password"]))

# JVM selfCheck PilotLogic + FastLogic
jdk = "/data/muse-workspace/tools/jdk17/bin"
with tempfile.TemporaryDirectory() as td:
    main = pathlib.Path(td)/"T.java"
    main.write_text(
        "import com.yusf.opencodelinux.*;\n"
        "public class T{public static void main(String[] a){"
        "System.out.println(PilotLogic.selfCheck());"
        "System.out.println(FastLogic.selfCheck());}}\n")
    src = [str(ROOT/"app/src/com/yusf/opencodelinux/PilotLogic.java"),
           str(ROOT/"app/src/com/yusf/opencodelinux/FastLogic.java"),
           str(main)]
    r = subprocess.run([jdk+"/javac","-d",td]+src, capture_output=True, text=True)
    check("javac logic", r.returncode == 0)
    if r.returncode: print(r.stderr[-2000:])
    r = subprocess.run([jdk+"/java","-cp",td,"T"], capture_output=True, text=True)
    print(r.stdout.strip())
    check("PilotLogic selfCheck PASS", "PASS" in r.stdout and "FAIL" not in r.stdout.splitlines()[0] if r.stdout else False)

print("FAILS", fails)
sys.exit(1 if fails else 0)
