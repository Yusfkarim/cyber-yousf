#!/bin/sh
# v3.14 simulation: interrupted download resume + corrupt hash rejection.
set -u
DIR=/data/muse-workspace/projects/opencode-linux-app/bundle-host
URL="https://recommend-television-champion-ralph.trycloudflare.com/cyber-yousf/claude-fcc-3.13-1.tar.gz"
EXPECT=0e36af21f75401d6fe3d7779bda05c1d143d95c57c3225a2e93a4355d1e6e8e4
SIZE=245607220
T=$DIR/sim-test
mkdir -p "$T"
cd "$T" || exit 1
rm -f part.bin

echo "== 1) partial download 0..52428799 (simulated interruption)"
curl -s -m 120 -r 0-52428799 -o part.bin -w "http=%{http_code} got=%{size_download}\n" "$URL"
ls -l part.bin

echo "== 2) resume with Range from exact partial size"
HAVE=$(stat -c %s part.bin)
curl -s -m 300 -r "$HAVE-" -D headers.txt -o rest.bin -w "http=%{http_code} got=%{size_download}\n" "$URL"
grep -iE "^HTTP|content-range" headers.txt
cat rest.bin >> part.bin
ls -l part.bin
[ "$(stat -c %s part.bin)" = "$SIZE" ] && echo "SIZE_OK" || echo "SIZE_BAD"
H=$(sha256sum part.bin | cut -d" " -f1)
echo "resumed sha256=$H"
[ "$H" = "$EXPECT" ] && echo "RESUME_HASH_OK" || echo "RESUME_HASH_BAD"

echo "== 3) corrupt one byte -> hash must mismatch (app deletes, never extracts)"
cp part.bin corrupt.bin
printf "X" | dd of=corrupt.bin bs=1 seek=123456789 conv=notrunc status=none
CH=$(sha256sum corrupt.bin | cut -d" " -f1)
echo "corrupt sha256=$CH"
[ "$CH" != "$EXPECT" ] && echo "CORRUPT_REJECTED_OK" || echo "CORRUPT_NOT_DETECTED_BAD"

echo "== 4) range edge cases on local bundle server"
curl -s -m 5 -r 245607220- -o /dev/null -w "beyond-eof http=%{http_code}\n" "http://127.0.0.1:18099/cyber-yousf/claude-fcc-3.13-1.tar.gz"
curl -s -m 5 -r -100 -o /dev/null -w "suffix http=%{http_code} got=%{size_download}\n" "http://127.0.0.1:18099/cyber-yousf/claude-fcc-3.13-1.tar.gz"
curl -s -m 5 -I "http://127.0.0.1:18099/cyber-yousf/claude-fcc-3.13-1.tar.gz" | grep -iE "^HTTP|content-length|accept-ranges"
curl -s -m 5 -o /dev/null -w "other-path http=%{http_code}\n" "http://127.0.0.1:18099/../../etc/passwd"
rm -f part.bin rest.bin corrupt.bin headers.txt
echo "SIM_DONE"
