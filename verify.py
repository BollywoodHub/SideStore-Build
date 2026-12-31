# SPDX-License-Identifier: AGPL-3.0-only
"""Read the two archives without unpacking or executing them. Python 3.9+."""
import hashlib
import io
import plistlib
import struct
import sys
import zipfile
from pathlib import Path

APP = "com.SideStore.SideStore"
VERSION = "0.7.0-pr.17+1329dac"
ROOT = "Payload/SideStore.app/"
WIDGET = ROOT + "PlugIns/AltWidgetExtension.appex/"
BACKUP = "Payload/SideBackup.app/"
MARKERS = (b"X-Apple-Client-App-Name", b"X-Apple-I-Client-Bundle-Id")


def check(ok, label):
    if not ok:
        raise ValueError(label)


def inspect_zip(z, root):
    files = z.infolist()
    check(len(files) == len(set(z.namelist())), "Duplicate ZIP entries")
    check(sum(f.file_size for f in files) < 1024**3, "Unexpected archive size")
    for f in files:
        p = f.filename
        check(p == "Payload/" or p.startswith(root), "Unexpected file: " + p)
        check("\\" not in p and ".." not in p.split("/") and ":" not in p, p)
        check((f.external_attr >> 16) & 0o170000 != 0o120000, "Symlink: " + p)
        check(not f.flag_bits & 1, "Encrypted entry: " + p)
        check(not p.lower().endswith((".mobileprovision", ".p12", ".p8", ".pem", ".key", ".mobiledevicepairing")), p)
    check(z.testzip() is None, "ZIP CRC error")


def arm64(data):
    if data[:4] == b"\xca\xfe\xba\xbe":
        count = struct.unpack_from(">I", data, 4)[0]
        for i in range(count):
            cpu, _, pos, size, _ = struct.unpack_from(">5I", data, 8 + 20*i)
            if cpu == 0x0100000C:
                check(pos + size <= len(data), "Invalid arm64 slice")
                return data[pos:pos+size]
        raise ValueError("Missing arm64 slice")
    return data


def inspect_macho(data):
    data = arm64(data)
    magic, cpu, _, kind, count, length, _, _ = struct.unpack_from("<8I", data)
    check((magic, cpu, kind) == (0xfeedfacf, 0x0100000C, 2), "Expected an arm64 executable")
    pos = 32
    ios = False
    ent = None
    for _ in range(count):
        cmd, size = struct.unpack_from("<II", data, pos)
        check(size >= 8 and pos + size <= 32 + length <= len(data), "Invalid Mach-O command")
        if cmd == 0x32:
            ios = struct.unpack_from("<I", data, pos+8)[0] == 2  # PLATFORM_IOS
        if cmd == 0x1d:
            off, n = struct.unpack_from("<II", data, pos+8)
            check(off + n <= len(data), "Truncated signature")
            blob = data[off:off+n]
            typ, total, slots = struct.unpack_from(">III", blob)
            check(typ == 0xfade0cc0 and total <= n, "Invalid signature container")
            for slot in range(slots):
                key, start = struct.unpack_from(">II", blob, 12 + slot*8)
                if key == 5:
                    tag, end = struct.unpack_from(">II", blob, start)
                    check(tag == 0xfade7171 and start+end <= total, "Bad entitlements")
                    ent = plistlib.loads(blob[start+8:start+end])
        pos += size
    check(ios and pos == 32 + length, "Expected an iOS device build")
    check(ent and ent.get("com.apple.security.application-groups"), "Missing app group")
    return ent


def inspect_bundle(z, root, bundle, executable):
    info = plistlib.loads(z.read(root+"Info.plist"))
    check(info["CFBundleIdentifier"] == bundle, "Unexpected bundle ID: "+info["CFBundleIdentifier"])
    check(info["CFBundleExecutable"] == executable, "Unexpected executable")
    check("iPhoneOS" in info["CFBundleSupportedPlatforms"], "Simulator build")
    if bundle == APP:
        check(info["CFBundleShortVersionString"] == VERSION, "Unexpected build version")
        check(1 in info["UIDeviceFamily"], "No iPhone support")
        check(any("sidestore" in e.get("CFBundleURLSchemes", []) for e in info["CFBundleURLTypes"]), "URL scheme")
    ent = inspect_macho(z.read(root + executable))
    if root != BACKUP:
        check(ent.get("application-identifier") == "XYZ0123456."+bundle, "Unexpected identity")
        check("group."+APP in ent["com.apple.security.application-groups"], "Unexpected app group")
    print(bundle, info["CFBundleShortVersionString"], "arm64 iPhoneOS", "min iOS", info.get("MinimumOSVersion"))


def verify(path):
    with zipfile.ZipFile(path) as z:
        inspect_zip(z, ROOT)
        bundles = {p for p in z.namelist() if p.endswith((".app/Info.plist", ".appex/Info.plist"))}
        check(bundles == {ROOT+"Info.plist", WIDGET+"Info.plist"}, "Unexpected app or extension")
        inspect_bundle(z, ROOT, APP, "SideStore")
        inspect_bundle(z, WIDGET, APP+".AltWidget", "AltWidgetExtension")
        with zipfile.ZipFile(io.BytesIO(z.read(ROOT+"SideBackup.ipa"))) as backup:
            inspect_zip(backup, BACKUP)
            inspect_bundle(backup, BACKUP, APP+".SideBackup", "SideBackup")
        candidates = [ROOT+"SideStore"] + [n for n in z.namelist() if n.startswith(ROOT+"Frameworks/") and ".framework/" in n and n.rsplit("/", 1)[0].endswith(".framework")]
        check(any(all(m in data for m in MARKERS) for data in map(z.read, candidates)), "Missing SideSign PR17 header names")
        print("Both SideSign PR17 header names found")
    print("IPA SHA-256", hashlib.sha256(path.read_bytes()).hexdigest())
    print("Static checks passed. No device installation or Apple sign-in tested.")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
