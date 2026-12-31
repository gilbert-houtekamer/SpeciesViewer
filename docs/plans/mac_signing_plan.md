# Signing the Mac app, so it opens with a normal double-click

*Plan, 30 Dec 2026. To be done before release 0.6.4. 31 Dec: Apple accepted the account,
and a trial build of 0.6.4.dev was signed and approved on the Mac, without remarks. Still to do:
use that app (list below), and the real test with a browser download.*

**What it gives the user.** Today the Mac refuses SpeciesViewer the first time, and again
after each update: *System Settings ▸ Privacy & Security ▸ Open Anyway*, plus a password.
With an app that is signed and checked by Apple ("notarised") the Mac asks once whether to
open a program from the internet, and that is all.

**What it does not change.** SpeciesViewer stays a ZIP on GitHub, not in the App Store, and
stays GPL-3. ExifTool is still installed separately.

## What only the account owner can do (once)

1. Wait for Apple to accept the developer account, and accept the agreements in it.
2. **Make the certificate** on the Mac that builds. The kind is **Developer ID Application**.
   Not "Mac Development", "Apple Development" or "Mac App Distribution": those are refused.
   - Without Xcode: Keychain Access ▸ Certificate Assistant ▸ *Request a Certificate From a
     Certificate Authority*, saved to disk; then developer.apple.com ▸ Certificates ▸ + ▸
     Developer ID Application ▸ G2 Sub-CA, upload that file, download the certificate and
     double-click it. The request makes the private key, so it must be made on this Mac.
   - With Xcode: Settings ▸ Accounts ▸ Manage Certificates ▸ +.
   With a personal account, the certificate is expected to carry the owner's own name.
3. **Back the certificate up** with its private key (Keychain Access ▸ export as .p12, with
   a password), somewhere safe outside the repository.
4. Make an **app-specific password** at account.apple.com, and store it in the Mac's keychain:
   `xcrun notarytool store-credentials speciesviewer` asks for the Apple ID, the team ID and
   that password. The scripts then only use the name `speciesviewer`.

Certificate, passwords and team ID never go into git.

## How to build

    python tools/svr_mac_sign.py            # is this Mac ready? Changes nothing
    python tools/svr_build_zip.py --sign    # signed, checked by Apple, then the ZIP

    python tools/svr_build_zip.py --sign --sent NUMBER   # built and sent before: only finish it

- **The first time, stay at the Mac.** It asks whether *codesign* may use the key: login password,
  then *Always Allow*. Answer within a few minutes, or signing stops with "timestamps differ".
- **Keep the Mac unlocked until Apple has answered.** While it is locked the kept sign-in cannot be
  read; the script waits and goes on after unlocking. No answer is not a refusal.

Without `--sign` the build is as before: for own testing, and it says so.

## What changed in the build (written 31 Dec; McClaude tries it on the Mac)

1. `tools/SpeciesViewer.spec`: pass `codesign_identity` (from the environment variable
   `SV_SIGN_IDENTITY`, which `--sign` fills with the certificate it finds in the keychain) and `entitlements_file` to `EXE()`. Without the variable the build
   stays as it is now, so a test build needs no certificate. With an identity, PyInstaller
   signs every library in the app and switches on Apple's stricter "hardened runtime".
2. `tools/entitlements.plist`: the exceptions the app needs under that runtime. Two:
   `allow-unsigned-executable-memory`, and `com.apple.security.automation.apple-events` (F1
   reuses the open manual tab through AppleScript; without it that fails in silence). Add
   another only when a test shows it is needed.
3. `tools/svr_mac_sign.py`, called by `finish_mac` in `tools/svr_build_zip.py`, in this order:
   sign → verify (`codesign --verify --deep --strict`) → ZIP the app with `ditto` →
   `xcrun notarytool submit … --keychain-profile speciesviewer --wait` →
   `xcrun stapler staple SpeciesViewer.app` → `spctl --assess --type execute -v` → make the
   ZIP to hand out. **The ZIP must be made after the stapling.** If Apple refuses, show
   `notarytool log`, which names the file at fault, and make no ZIP.

## What can go wrong

- **The app starts but a part does not work.** The stricter runtime blocks things silently.
  Test from the ZIP, not from source: the AI (its graphics models), a RAW, a HEIC, ExifTool,
  the PhotoLab button, F1, *Get location*, and publishing a day.
- **One library is not signed.** Apple then refuses the whole app; the log says which.
- **Apple's answer can take long.** Usually minutes, but developers have reported hours. So
  not on release day for the first time: do a trial with a test build.

## The real test

Download the ZIP **with a browser** on a Mac (or a Mac account) that never had SpeciesViewer,
and double-click. A ZIP copied from a USB disk is not checked by the Mac and proves nothing.

## Texts to change at the release

`docs/install.md`, `docs/manual/getstarted/get-started.md`, `README.md`,
`tools/Read me first (Mac).txt`, the release page, and
`docs/technical/05-release-checklist.md` (chapter 4): take out *Open Anyway*.
