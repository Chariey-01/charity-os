# CharityOS Android APK

## This build

| Item | Value |
|---|---|
| File | `charityos-1.0.1-debug.apk` |
| SHA-256 | `dc7e7272ece86b516db9872c4a338728670d0eb670ee8eb13c0a50fd3708c777` |
| Package | `app.charityos.twa` |
| Version | 1.0.1 (code 2) |
| Build type | debug |
| Built | 2 January 2027 |
| Opens | `https://charityos-backend.vercel.app/#/today` |
| Signing certificate SHA-256 | `19:AD:81:0A:84:C7:D3:2A:0E:45:59:6E:90:DE:0C:D0:DA:F1:BF:2C:00:09:EC:F8:55:9C:BA:49:B6:28:7F:73` |
| Min / target SDK | 24 / 34 |

The APK is a Trusted Web Activity around the existing PWA. It is not a rewrite.

Download: the file is attached to the audit artifacts as `/opt/cursor/artifacts/charityos-1.0.1-debug.apk`. GitHub Releases were not created from this agent because release publishing needs owner action on the repository.

## Install

1. Copy the APK to the phone.
2. Allow installs from that source if Android asks.
3. Open CharityOS and sign in.
4. If an address bar appears, Digital Asset Links have not verified. After this branch is deployed, `https://charityos-backend.vercel.app/.well-known/assetlinks.json` must show package `app.charityos.twa` and the fingerprint above.

## What was tested

- APK built and signature-verified with `apksigner`.
- Package name, label CharityOS, and version read with `aapt`.
- No emulator: `/dev/kvm` is not available.
- No physical phone.

## Signed release

A Play or sideload update that replaces a previously installed release needs the original keystore. That keystore was not available here. Do not commit a keystore. To produce a release build, set a private keystore and replace the debug fingerprint in `frontend/public/.well-known/assetlinks.json`.

Rebuild:

```bash
cd android
./gradlew assembleDebug
```
