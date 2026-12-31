#!/bin/bash
# SPDX-License-Identifier: AGPL-3.0-only
set -euo pipefail

root="$(cd "$(dirname "$0")" && pwd)"
out="$root/dist"
temp="$(mktemp -d)"
app="$temp/SideStore"
main=a6cb0e7b5cbe8ab5feef2a357dc9a6bdd6ad5aa0
parent=752d1ef602aa792a432ffa1e71646dc1ecf7363c
patch=1329dacc25dd49aeb37523c4befe3f1e9ca2cce8
version=0.7.0-pr.17+1329dac
lock=AltStore.xcodeproj/project.xcworkspace/xcshareddata/swiftpm/Package.resolved
mkdir "$out"

if [[ -d /Applications/Xcode_27.2.app/Contents/Developer ]]; then
    export DEVELOPER_DIR=/Applications/Xcode_27.2.app/Contents/Developer
fi
xcodebuild -version | tee "$out/toolchain.txt"
# The Intel runner no longer has Homebrew bottles for ldid and its libraries.
# Use the standalone, pinned macOS executable only in this temporary directory.
arch="$(uname -m)"
case "$arch" in
    arm64)  sha=99b8c3052c188184e259b9c512f8ceb7c40ca89e44c99bb96b38c4bd635ff4df ;;
    x86_64) sha=d15baf446b7908b202210f3d852e8ba794c6fba4d7f83fe55f9db89b2a2ff9f6 ;;
    *) echo "Unsupported build host"; exit 1 ;;
esac
tool="https://github.com/ProcursusTeam/ldid/releases/download/v2.1.5-procursus8/ldid_macosx_$arch"
mkdir "$temp/bin"
curl --proto '=https' --proto-redir '=https' --retry 3 -fsSL "$tool" -o "$temp/bin/ldid"
echo "$sha  $temp/bin/ldid" | shasum -a 256 -c -
chmod 755 "$temp/bin/ldid"
export PATH="$temp/bin:$PATH"
echo "$sha  $tool" >> "$out/toolchain.txt"

echo "Checking SideStore and both submodules"
git init -q "$app"
cd "$app"
git remote add origin https://github.com/SideStore/SideStore.git
git fetch --depth 1 --no-tags origin "$main"
git checkout -q --detach FETCH_HEAD
test "$(git rev-parse HEAD)" = "$main"
git submodule update --init --recursive --depth 1
test "$(git -C Dependencies/minimuxer rev-parse HEAD)" = f7799c48a95a09ec4c94a8df58b0a55e0d8bb2bb
(
    cd Dependencies/SideSign
    test "$(git rev-parse HEAD)" = "$parent"
    git fetch --no-tags --depth 2 origin "$patch" || git fetch --no-tags --depth 2 origin refs/pull/17/head
    test "$(git rev-parse FETCH_HEAD)" = "$patch"
    git checkout -q --detach FETCH_HEAD
    test "$(git rev-parse HEAD^)" = "$parent"
    test "$(git rev-parse 'HEAD^{tree}')" = 4f900e9771888ac4647f2820054802676fcdc7b9
    git diff --check "$parent" HEAD
    git diff --stat "$parent" HEAD
    git diff "$parent" HEAD > "$out/SideSign-17.patch"
)
git submodule status | tee "$out/submodules.txt"
echo "$main" > "$out/sidestore.txt"
cp "$lock" "$out/Package.resolved"
cp "$root/README.md" "$root/verify.py" "$root/build.sh" "$out/"
cp LICENSE "$out/LICENSE"
# Prepare a separate copy of the exact source tree before running Xcode.
COPYFILE_DISABLE=1 tar -czf "$temp/SideStore-source.tar.gz" --exclude='.git' -C "$temp" SideStore

echo "Archiving SideStore $version for iPhone"
if ! NSUnbufferedIO=YES make -B build BUILD_CONFIG=Release MARKETING_VERSION="$version" 2>&1 | tee "$temp/archive.log" | awk '
    /^Resolve Package Graph|^Resolved source packages|^Building targets|^ComputeTargetDependencyGraph|^\*\* ARCHIVE/ { print; fflush() }
    /^SwiftDriver |^SwiftCompile |^CompileC |^Ld / { if (++n % 100 == 1) { print "Compile and link commands processed:", n; fflush() } }
'; then
    grep -Ei 'error:|failed to|could not resolve|unable to|fatal:' "$temp/archive.log" | tail -n 40 || true
    tail -n 24 "$temp/archive.log"
    exit 1
fi
tail -n 4 "$temp/archive.log"
python3 - "$out/Package.resolved" "$lock" <<'PY'
import json, sys
def pins(path):
    with open(path, encoding="utf-8") as f:
        return {p["identity"]: (p["location"], p["state"]) for p in json.load(f)["pins"]}
before, after = map(pins, sys.argv[1:])
if not before or before != after:
    raise SystemExit("Package dependencies changed during archive")
print(f"Verified {len(before)} Swift package pins")
PY
make fakesign > "$temp/entitlements.log" 2>&1 || { tail -n 25 "$temp/entitlements.log"; exit 1; }
make ipa > "$temp/ipa.log" 2>&1 || { tail -n 25 "$temp/ipa.log"; exit 1; }
cp SideStore.ipa "$out/SideStore-PR17.ipa"
cd "$out"
python3 verify.py SideStore-PR17.ipa | tee verification.txt
shasum -a 256 SideStore-PR17.ipa | tee SHA256SUMS
cp "$temp/SideStore-source.tar.gz" "$root/SideStore-source.tar.gz"
