# Cyber Yusf netid: export virtual MAC identity for new shells.
# v2.2: proxy removed - proxy env is always unset, connection is direct.
# Config written by `netid` / Access tab: /root/work/.cyber-netid (persisted)
_cyber_cfg=/root/work/.cyber-netid
[ -f "$_cyber_cfg" ] || _cyber_cfg=/etc/cyber-netid
if [ -f "$_cyber_cfg" ]; then
  CYBER_VIRTUAL_IP=$(grep '^CYBER_VIRTUAL_IP=' "$_cyber_cfg" 2>/dev/null | tail -n 1 | cut -d= -f2-)
  CYBER_VIRTUAL_MAC=$(grep '^CYBER_VIRTUAL_MAC=' "$_cyber_cfg" 2>/dev/null | tail -n 1 | cut -d= -f2-)
  [ -n "$CYBER_VIRTUAL_IP" ] && export CYBER_VIRTUAL_IP
  [ -n "$CYBER_VIRTUAL_MAC" ] && export CYBER_VIRTUAL_MAC
fi
unset CYBER_PROXY http_proxy https_proxy all_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY
unset _cyber_cfg
