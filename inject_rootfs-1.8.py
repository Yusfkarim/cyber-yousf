import tarfile, io, os, shutil, time
PROJ = "/data/muse-workspace/projects/opencode-linux-app"
files = {
    "usr/local/bin/netid": (f"{PROJ}/app/assets/netid", 0o755),
    "usr/local/bin/ip": (f"{PROJ}/app/assets/cyber-ip", 0o755),
    "usr/local/bin/phone": (f"{PROJ}/app/assets/phone", 0o755),
    "etc/profile.d/cyber-netid.sh": (f"{PROJ}/app/assets/cyber-netid.sh", 0o644),
}
etc_netid = b"CYBER_VIRTUAL_IP=10.13.37.2\nCYBER_VIRTUAL_MAC=02:13:37:00:00:02\nCYBER_PROXY=\n"
# work/rootfs tree (for qemu test)
for dst, (src, mode) in files.items():
    p = os.path.join(PROJ, "work/rootfs", dst)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    shutil.copyfile(src, p); os.chmod(p, mode)
with open(os.path.join(PROJ, "work/rootfs/etc/cyber-netid"), "wb") as f:
    f.write(etc_netid)
print("work/rootfs updated", flush=True)
# rootfs.tar.gz rewrite
src_tar = f"{PROJ}/app/assets/rootfs.tar.gz"
tmp_tar = f"{PROJ}/app/assets/rootfs.tar.gz.new"
skip = set(files) | {"etc/cyber-netid"}
t0 = time.time(); n = 0
with tarfile.open(src_tar, "r:gz") as tin, tarfile.open(tmp_tar, "w:gz", compresslevel=6) as tout:
    for m in tin:
        if m.name in skip:
            print("skip old", m.name); continue
        if m.isfile():
            tout.addfile(m, tin.extractfile(m))
        else:
            tout.addfile(m)
        n += 1
    for dst, (src, mode) in files.items():
        data = open(src, "rb").read()
        ti = tarfile.TarInfo(dst); ti.size = len(data); ti.mode = mode
        ti.mtime = int(time.time()); ti.uname = ti.gname = "root"
        tout.addfile(ti, io.BytesIO(data))
        print("added", dst, len(data))
    ti = tarfile.TarInfo("etc/cyber-netid"); ti.size = len(etc_netid); ti.mode = 0o644
    ti.mtime = int(time.time()); ti.uname = ti.gname = "root"
    tout.addfile(ti, io.BytesIO(etc_netid))
os.replace(tmp_tar, src_tar)
print(f"done members={n} seconds={time.time()-t0:.0f} size={os.path.getsize(src_tar)}")
