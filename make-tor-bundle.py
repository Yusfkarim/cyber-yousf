#!/usr/bin/env python3
"""Build app/assets/tor-bundle.tar.gz for Cyber Yousf 3.44.

Why: on the real phone (3.43) the first-use `apk add tor privoxy`
inside Alpine failed even with internet on, so the IP Changer never
started. 3.44 bundles the exact Alpine v3.22 aarch64 binaries inside
the APK; first switch extracts them locally, zero download.

Pinned packages (Alpine v3.22, aarch64, dl-cdn.alpinelinux.org).
Each .apk is verified against the pinned SHA256 below before use.
The packages are also signed by Alpine (key
alpine-devel@lists.alpinelinux.org-616ae350, present in the phone
rootfs /etc/apk/keys); signature + APKINDEX checksum were verified
when these pins were created (2026-12-24).

Only the needed files are bundled:
  tor 0.4.9.18-r0      usr/bin/tor            (geoip 26 MB skipped:
                                               not needed to bootstrap)
  privoxy 3.0.34-r3    usr/sbin/privoxy       (templates/actions not
                                               needed: generated conf)
  lyrebird 0.6.1-r6    usr/bin/lyrebird       (obfs4 transport;
                                               + obfs4proxy symlink)
  libseccomp 2.6.2-r0  usr/lib/libseccomp.so.2.6.2 (+ .so.2 symlink)
                       the ONLY tor/privoxy library missing from the
                       bundled rootfs. All other NEEDED libraries
                       (libssl/libcrypto/libevent/libcap/liblzma/
                       libzstd/libz/libpcre/libpcreposix/musl) are
                       already in rootfs.tar.gz (Alpine 3.22.1);
                       test-3.44.py verifies the full closure.
Binaries are already stripped by Alpine; no further stripping.

Usage: python3 make-tor-bundle.py [--out PATH] [--cache DIR]
Downloads go to the cache dir (default work/tor-bundle-cache);
cached files are re-used only if their SHA256 matches the pin.
Output is deterministic (sorted entries, mtime/uid/gid zeroed,
gzip level 9, gzip mtime 0).
"""
import argparse, gzip, hashlib, io, json, os, sys, tarfile
import urllib.request

CDN = "https://dl-cdn.alpinelinux.org/alpine/v3.22"
BUNDLE_ID = "3.44-tor0.4.9.18-privoxy3.0.34-lyrebird0.6.1-libseccomp2.6.2"

# name, version, repo, sha256 of .apk, {member-in-apk: path-in-bundle}
PACKAGES = [
    ("tor", "0.4.9.18-r0", "community",
     "3d86a08523d40ae21fbe5bacf018d789b638b98aeb04905241eaec8271260a9d",
     {"usr/bin/tor": "usr/bin/tor"}),
    ("privoxy", "3.0.34-r3", "main",
     "25608176a4909271fdfd50c7c13e85675f4dfa34a3b72c9a44bfbae7d12fc451",
     {"usr/sbin/privoxy": "usr/sbin/privoxy"}),
    ("lyrebird", "0.6.1-r6", "community",
     "00a7ec20ec6dd757fd6a3d5b00d143bb8dfd042b62ffd3749687df38eec0ac28",
     {"usr/bin/lyrebird": "usr/bin/lyrebird"}),
    ("libseccomp", "2.6.2-r0", "main",
     "b215f208ebd74a1704bf3f7f796bc2f424c56c5e39cfcc6f9273ae66a714e0bf",
     {"usr/lib/libseccomp.so.2.6.2": "usr/lib/libseccomp.so.2.6.2"}),
]
SYMLINKS = {
    "usr/bin/obfs4proxy": "lyrebird",
    "usr/lib/libseccomp.so.2": "libseccomp.so.2.6.2",
}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def fetch_apk(name, version, repo, pin, cache):
    fname = "%s-%s.apk" % (name, version)
    path = os.path.join(cache, fname)
    if os.path.exists(path):
        data = open(path, "rb").read()
        if sha256(data) == pin:
            print("cached", fname, len(data))
            return data
        print("cache hash mismatch, re-downloading", fname)
    url = "%s/%s/aarch64/%s" % (CDN, repo, fname)
    print("GET", url)
    req = urllib.request.Request(url, headers={"User-Agent": "cyber-yousf-bundle"})
    with urllib.request.urlopen(req, timeout=180) as r:
        data = r.read()
    got = sha256(data)
    if got != pin:
        sys.exit("SHA256 MISMATCH %s\n pinned %s\n got    %s" % (fname, pin, got))
    os.makedirs(cache, exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    print("ok", fname, len(data), "sha256 verified")
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="app/assets/tor-bundle.tar.gz")
    ap.add_argument("--cache", default="work/tor-bundle-cache")
    args = ap.parse_args()

    files = {}          # bundle path -> (data, mode)
    pkg_meta = []
    for name, version, repo, pin, members in PACKAGES:
        raw = fetch_apk(name, version, repo, pin, args.cache)
        # .apk = concatenated gzip streams; gzip.decompress reads all.
        tf = tarfile.open(fileobj=io.BytesIO(gzip.decompress(raw)))
        info = tf.extractfile(".PKGINFO").read().decode("utf-8", "replace")
        fields = {}
        for line in info.splitlines():
            if " = " in line:
                k, v = line.split(" = ", 1)
                fields.setdefault(k.strip(), v.strip())
        assert fields.get("pkgname") == name, (name, fields)
        assert fields.get("pkgver") == version, (name, fields)
        assert fields.get("arch") == "aarch64", (name, fields)
        for src, dst in members.items():
            m = tf.getmember(src)
            data = tf.extractfile(m).read()
            assert data[:4] == b"\x7fELF" and data[18:20] == b"\xb7\x00", \
                (src, "not an aarch64 ELF")
            files[dst] = (data, 0o755)
            print(" bundle", dst, len(data), sha256(data)[:16])
        pkg_meta.append({"name": name, "version": version, "repo": repo,
                         "apk": "%s-%s.apk" % (name, version),
                         "apkSha256": pin,
                         "url": "%s/%s/aarch64/%s-%s.apk"
                                % (CDN, repo, name, version)})

    manifest = {
        "bundleId": BUNDLE_ID,
        "alpine": "v3.22",
        "arch": "aarch64",
        "packages": pkg_meta,
        "files": {p: {"size": len(d), "sha256": sha256(d)}
                  for p, (d, _m) in sorted(files.items())},
        "symlinks": SYMLINKS,
        "rootfsLibsAssumed": [
            "libc.musl-aarch64.so.1", "libcap.so.2", "libcrypto.so.3",
            "libevent-2.1.so.7", "liblzma.so.5", "libpcre.so.1",
            "libpcreposix.so.0", "libssl.so.3", "libz.so.1",
            "libzstd.so.1"],
        "note": "geoip/geoip6 and privoxy templates intentionally "
                "omitted (not needed to bootstrap/proxy).",
    }
    files["usr/share/cyber-tor/bundle.json"] = (
        (json.dumps(manifest, indent=1, sort_keys=True) + "\n").encode(),
        0o644)

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "wb") as raw_out:
        with gzip.GzipFile(filename="", mode="wb", compresslevel=9,
                           fileobj=raw_out, mtime=0) as gz:
            with tarfile.open(fileobj=gz, mode="w",
                              format=tarfile.PAX_FORMAT) as tf:
                for path in sorted(set(list(files) + list(SYMLINKS))):
                    if path in SYMLINKS:
                        ti = tarfile.TarInfo(path)
                        ti.type = tarfile.SYMTYPE
                        ti.linkname = SYMLINKS[path]
                        ti.mode = 0o777
                        ti.mtime = 0
                        tf.addfile(ti)
                    else:
                        data, mode = files[path]
                        ti = tarfile.TarInfo(path)
                        ti.size = len(data)
                        ti.mode = mode
                        ti.mtime = 0
                        ti.uid = ti.gid = 0
                        ti.uname = ti.gname = ""
                        tf.addfile(ti, io.BytesIO(data))
    data = open(args.out, "rb").read()
    print("BUNDLE", args.out, len(data), "bytes")
    print("BUNDLE md5", hashlib.md5(data).hexdigest())
    print("BUNDLE sha256", sha256(data))
    print("BUNDLE_ID", BUNDLE_ID)


if __name__ == "__main__":
    main()
