# MegaHertz Beta 5 · Mac Intel

Target: macOS Monterey 12.7.6, Intel x86_64. Electron is pinned to **43.8.13**:
44 and later require Ventura. The official runtime ZIP must match SHASUMS256.txt.

The application uses the same approved console and advertising services as the
Windows beta. The rejected mixer prototype is not enabled or bundled. The bundle
does not include personal Estudio/Redacción data or any user's audio.

## Reproducible package

```sh
python3 desktop/assemble-mac.py electron-v43.8.13-darwin-x64.zip SHASUMS256.txt build/mac
rcodesign sign --code-signature-flags main:runtime \
  --entitlements-xml-file main:desktop/mac-entitlements.plist build/mac/MegaHertz.app
python3 desktop/verify-mac.py build/mac/MegaHertz.app
```

Use a fresh output directory. After signing, `assemble-mac.py`'s `pack()` function
creates a ZIP that preserves symlinks and executable permissions. Re-extract it
with `extract_runtime()` and run `verify-mac.py` again before distribution.

`verify-mac.py` checks Mach-O page digests, local ad-hoc signature flags, root and
nested helper Info.plist/resource seals, symlinks and application-file hashes.
This is an offline integrity check, **not** Apple's trust/notarization assessment.
The `rcodesign verify` command itself currently warns that its verification is
buggy and reports an empty CMS error for ad-hoc signatures; it is not used as a
successful release check.

## Validation and remaining release gates

- 188 existing/desktop checks pass: 26 Node unit checks plus 162 console cases.
- 3 packaging unit checks pass, including ZIP round trip and unsafe-path rejection.
- Signed package integrity: 15 Intel Mach-O binaries, 14 symlinks and 19 application files.
- No physical Mac/Monterey launch or two-device audio test has been performed here.
- Signing is ad hoc. A Developer ID certificate and Apple notarization remain
  necessary for normal trusted public distribution. Do not disable Gatekeeper.
- Before ending the beta: confirm launch in Monterey, file import/relaunch,
  independent AIRE/CUE, complete campaign/break playback, backup restore and
  sustained unattended operation on real hardware.

This branch prepares a private testing deliverable. It does not publish the app
download publicly or modify production web authentication.
