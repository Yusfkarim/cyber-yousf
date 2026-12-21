import pathlib
p=pathlib.Path('/data/muse-workspace/projects/opencode-linux-app/app/src/com/yusf/opencodelinux/MainActivity.java')
s=p.read_text()
a='''+ "RULE: Do ALL phone work directly on the REAL phone via this bridge/Shizuku, not only inside the Linux sandbox. "
                    + "WiFi/Bluetooth/apps/settings/files/screen/host shell = bridge first (phone helper). Sandbox Linux is only for coding/tools/files in /root/work.\\n\\n"'''
b='''+ "RULE (owner): EVERY command/request you receive, do it on the REAL PHONE via this bridge/Shizuku/root, "
                    + "UNLESS the user explicitly says do it on your own system/Linux/sandbox. Default target is always the phone, "
                    + "never the Linux sandbox. WiFi/Bluetooth/apps/settings/files/screen/host shell = bridge first (phone helper).\\n\\n"'''
assert a in s; s=s.replace(a,b)
# append v30 rule block after v29 block
anchor='''                if (agents.exists() && !readText(agents).contains("netid")) {'''
block='''                if (agents.exists() && !readText(agents).contains("cyber-v30")) {
                    String extra = "\\n<!-- cyber-v30 -->\\n"
                            + "RULE (owner): EVERY command/request, do it on the REAL PHONE via the phone bridge/Shizuku/root, "
                            + "UNLESS the user explicitly says do it on your own system/Linux/sandbox. "
                            + "Default target is always the phone. Only coding/workspace files the user asks for in Linux stay in /root/work.\\n";
                    try (OutputStream os = new FileOutputStream(agents, true)) {
                        os.write(extra.getBytes(StandardCharsets.UTF_8));
                    }
                }
'''
assert anchor in s; s=s.replace(anchor, block+anchor,1)
p.write_text(s); print('rule patched')
