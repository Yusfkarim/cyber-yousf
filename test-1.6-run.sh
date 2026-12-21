#!/bin/bash
cd /data/muse-workspace/projects/opencode-linux-app
R=work/rootfs
cp /etc/resolv.conf $R/etc/resolv.conf 2>/dev/null
PASS=0; FAIL=0
run() { chroot $R /bin/sh -c "$1" 2>&1; }
chk() { if echo "$2" | grep -q "$3"; then echo "PASS $1"; PASS=$((PASS+1)); else echo "FAIL $1"; FAIL=$((FAIL+1)); fi; }
OUT=$(run "netid help"); chk "netid help kurdish" "$OUT" "بەکارهێنان\|یارمەتی\|کوردی\|پرۆکسی"
run "netid set-ip 10.13.37.50" >/dev/null
run "netid set-mac 02:11:22:33:44:55" >/dev/null
OUT=$(run "netid show"); chk "netid show ip" "$OUT" "10.13.37.50"; chk "netid show mac" "$OUT" "02:11:22:33:44:55"
for f in "ip addr" "ip -4 addr" "ip a" "ip addr show"; do OUT=$(run "$f"); chk "$f cyber0" "$OUT" "cyber0"; chk "$f ip" "$OUT" "10.13.37.50"; done
OUT=$(run "ip link"); chk "ip link cyber0" "$OUT" "cyber0"; chk "ip link mac" "$OUT" "02:11:22:33:44:55"
OUT=$(run "ip -br addr"); echo "INFO ip -br addr first lines:"; echo "$OUT" | head -3
DIRECT=$(run "netid public-ip" | grep -oE "[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+" | head -1)
echo "direct public IP: $DIRECT"
echo "--- proxy-fetch live ---"
OUT=$(run "netid proxy-fetch"); echo "$OUT" | tail -5
NEWIP=$(run "netid public-ip" | grep -oE "[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+" | head -1)
echo "egress public IP via proxy: $NEWIP"
if [ -n "$NEWIP" ] && [ "$NEWIP" != "$DIRECT" ]; then echo "PASS proxy egress changed"; PASS=$((PASS+1)); else echo "FAIL proxy egress changed"; FAIL=$((FAIL+1)); fi
grep -q "localnet 127" $R/etc/proxychains/proxychains.conf $R/etc/proxychains.conf 2>/dev/null && { echo "PASS proxychains loopback localnet"; PASS=$((PASS+1)); } || { echo "FAIL proxychains loopback localnet"; FAIL=$((FAIL+1)); }
run "netid proxy off" >/dev/null; OUT=$(run "netid show"); chk "proxy off" "$OUT" "off\|کوژاوە\|نییە\|none"
run "netid reset" >/dev/null
echo "RESULT PASS=$PASS FAIL=$FAIL"
