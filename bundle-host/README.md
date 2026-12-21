# Cyber Yousf bundle host (v3.14)

The Claude/FCC bundle is no longer inside the APK (the ~523MB APK kept
corrupting on SIM-data downloads). APK 3.14 is 302,785,616 bytes, like
3.8. On first Claude enable the app downloads the bundle resumably
(HTTP Range, auto-retry/resume, progress % in shell language) and
verifies SHA-256 before extraction; a corrupt file is deleted and
re-downloaded, never extracted.

- Bundle: `claude-fcc-3.13-1.tar.gz`, 245,607,220 bytes,
  SHA-256 `0e36af21f75401d6fe3d7779bda05c1d143d95c57c3225a2e93a4355d1e6e8e4`
  (identical to the 3.13 in-APK bundle; phones that already extracted
  bundle 3.13-1 never download it).
- Mirrors baked into the app (same bytes, resume offset valid on both):
  1. `https://yousf2.fly.dev/cyber-yousf/claude-fcc-3.13-1.tar.gz` —
     permanent route in `/data/app.py` serving only this file from
     this directory. Added 2026-12-21 WITHOUT restarting the main
     server (restarting drops oc1-oc5/Kali/Android); live at the next
     main-server restart. Backup: `app.py.bak-pre-3.14` here.
  2. Cloudflare quick tunnel to `bundle_server.py` on 127.0.0.1:18099
     (immediate mirror; URL in `tunnel-url.txt`, dies on reboot —
     after a reboot mirror 1 covers it). Restart with
     `./start-bundle-host.sh` (new tunnel URL each time; only the URL
     baked into a given APK works for that APK).
- `bundle_server.py`: exact-path only, Range/206/416, HEAD, 404 else.
- Simulation `test-3.14-sim.sh` (log `sim.log`): 50MB partial +
  Range resume to full size, SHA-256 match; 1-byte corruption ->
  hash mismatch (rejected); 416/suffix/HEAD/404 edge cases pass.
- APK 3.14: versionCode 35, same signer as 3.13
  (SHA-256 e79da5f8c407f1bfa0909de14ecefc5ce80e88f0edb92bf47f73f3a896a68249),
  MD5 `02477f79edc5e047a375998caa255dfa`,
  GoFile https://gofile.io/d/Kj9gmX2a (uploaded size+MD5 match local).
- `build.sh` now fails if `app/assets/claude-fcc.tar.gz` reappears.
