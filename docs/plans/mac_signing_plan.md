# Signing the Mac app, so it opens with a normal double-click

*Plan, 30 Dec 2026. To be done before release 0.6.4. Nothing is built yet.*

**What it gives the user.** Today the Mac refuses SpeciesViewer the first time, and again
after each update: *System Settings ▸ Privacy & Security ▸ Open Anyway*, plus a password.
With an app that is signed and checked by Apple ("notarised") the Mac asks once whether to
open a program from the internet, and that is all.

**What it does not change.** SpeciesViewer stays a ZIP on GitHub, not in the App Store, and
stays GPL-3. ExifTool is still installed separately.

## What only the account owner can do (once)

1. Wait for Apple to accept the developer account, and accept the agreements in it.
2. **Make the certificate** on the Mac that builds: Xcode ▸ Settings ▸ Accounts ▸ Manage
   Certificates ▸ + ▸ **Developer ID Application**. Not "Apple Development" and not
   "Mac App Distribution": those are refused.
   With a personal account, the certificate is expected to carry the owner's own name.
3. **Back the certificate up** with its private key (Keychain Access ▸ export as .p12, with
   a password), somewhere safe outside the repository.
4. Make an **app-specific password** at account.apple.com, and store it in the Mac's keychain:
   `xcrun notarytool store-credentials speciesviewer` asks for the Apple ID, the team ID and
   that password. The scripts then only use the name `speciesviewer`.

Certificate, passwords and team ID never go into git.

## What changes in the build (McClaude, on the Mac)

1. `tools/SpeciesViewer.spec`: pass `codesign_identity` (from the environment variable
   `SV_SIGN_IDENTITY`) and `entitlements_file` to `EXE()`. Without the variable the build
   stays as it is now, so a test build needs no certificate. With an identity, PyInstaller
   signs every library in the app and switches on Apple's stricter "hardened runtime".
2. `tools/entitlements.plist`: the exceptions the app needs under that runtime. Start with
   `allow-unsigned-executable-memory`, and add another only when a test shows it is needed.
   Probable second one: `com.apple.security.automation.apple-events` (F1 reuses the open
   manual tab through AppleScript), with a sentence in `info_plist` that says why.
3. `tools/svr_build_zip.py`, `finish_mac`, in this order:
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
