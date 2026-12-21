#!/bin/sh
# Cyber Yousf v3.14 bundle host: local range server + cloudflare quick
# tunnel mirror. The permanent route is yousf2.fly.dev/cyber-yousf/...
# (in /data/app.py, live after next server restart); the tunnel gives
# immediate public access without restarting the main yousf2 server
# (which would drop oc1-oc5 / Kali / Android). Idempotent.
DIR=/data/muse-workspace/projects/opencode-linux-app/bundle-host
PORT=18099
if ! curl -s -m 2 -o /dev/null "http://127.0.0.1:$PORT/cyber-yousf/claude-fcc-3.13-1.tar.gz" -r 0-0; then
  nohup python3 "$DIR/bundle_server.py" >> "$DIR/server.log" 2>&1 &
  sleep 1
fi
echo "local range check:"
curl -s -m 5 -r 1000-1999 -o /dev/null -w "%{http_code} %{size_download}\n" \
  "http://127.0.0.1:$PORT/cyber-yousf/claude-fcc-3.13-1.tar.gz"
CF=/data/muse-workspace/projects/android-fly/cloudflared
if [ -x "$CF" ]; then
  if ! pgrep -f "cloudflared tunnel --url http://127.0.0.1:$PORT" >/dev/null; then
    nohup "$CF" tunnel --url "http://127.0.0.1:$PORT" --no-autoupdate \
      >> "$DIR/tunnel.log" 2>&1 &
  fi
  for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
    URL=$(grep -o "https://[a-z0-9-]*\.trycloudflare\.com" "$DIR/tunnel.log" | tail -1)
    [ -n "$URL" ] && break
    sleep 1
  done
  echo "tunnel: $URL"
  echo "$URL" > "$DIR/tunnel-url.txt"
fi
