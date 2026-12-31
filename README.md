# SideStore PR17 · unofficial test build

This independent build tests the proposed [SideSign fix for sign-in error −20970](https://github.com/SideStore/SideSign/pull/17).
The patch changes the client metadata submitted during Apple sign-in, identifies the client as Xcode and sets a fallback serial value. It still requires your own valid Apple account and verification. Never submit passwords, verification codes, pairing files or signing material to this repository.

## Exact sources

* [SideStore](https://github.com/SideStore/SideStore/tree/a6cb0e7b5cbe8ab5feef2a357dc9a6bdd6ad5aa0) at a6cb0e7
* [SideSign](https://github.com/SideStore/SideSign/tree/1329dacc25dd49aeb37523c4befe3f1e9ca2cce8) at 1329dac in place of its parent 752d1ef, [three changed files](https://github.com/SideStore/SideSign/pull/17/files)
* [minimuxer](https://github.com/SideStore/minimuxer/tree/f7799c48a95a09ec4c94a8df58b0a55e0d8bb2bb) at f7799c4 and the package revisions in SideStore's Package.resolved

Use a fresh checkout on macOS with Xcode 26.6 or 27.2, Git and Python 3.9 or later. Run `bash build.sh`. The script checks the SHA-256 of the [standalone ldid tool](https://github.com/ProcursusTeam/ldid/releases/tag/v2.1.5-procursus8) before using it with the upstream Release make targets for placeholder entitlements. It does not use a personal signing identity or provisioning profile. The app keeps the standalone SideStore bundle ID and may replace an existing installation when signed and installed.

## Check the download

GitHub Actions retains two artifacts for one day. Download **SideStore-PR17** and unzip it once. Run `python3 verify.py SideStore-PR17.ipa` and compare the SHA-256 with the build log. Checks cover the ZIP archives, app and extension metadata, iPhone binaries, app groups and the two header names from the patch. They cannot establish that Apple will accept a login or that a build is safe for every device.

The **SideStore-PR17-source** artifact contains the matching source tree with submodules before compilation. Build scripts and the exact SideSign patch are included alongside the IPA. This test build is provided without warranty under the [GNU AGPL v3](https://github.com/SideStore/SideStore/blob/a6cb0e7b5cbe8ab5feef2a357dc9a6bdd6ad5aa0/LICENSE). Upstream copyright notices and third-party licenses remain in their source trees.
