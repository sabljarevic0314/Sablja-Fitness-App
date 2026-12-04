---
name: release
description: >-
  Use this skill ONLY when the user explicitly asks to package, build the Windows installer/portable zip or Android APK,
  build the MSIX, cut a release, or prepare itch.io / Microsoft Store / Winget updates for Sablja Fitness.
---

# Sablja Fitness — Packaging & Release Checklist

## 1. Pre-Release Version & Seed Sync
1. Bump version in **all 3 places** together:
   - `calorie_app/config.py` (`APP_VERSION`)
   - `pyproject.toml` (`version`)
   - `installer/setup.iss`
2. Update `CHANGELOG.md`.
3. If seed food DBs changed, rebuild `seed/foods_seed.db` (ensuring `journal_mode=DELETE`):
   ```powershell
   .venv\Scripts\python tools/build_seed.py
   ```
4. Run full test suite:
   ```powershell
   .venv\Scripts\python -m pytest -q --tb=short tests
   ```

## 2. Build Packaged App & Inno Setup Installer
- Requires Windows Developer Mode enabled (Flutter plugin symlinks).
- Build to `build/windows_release` (avoids locking conflicts if a dev client is using `build/windows`):
  ```powershell
  $env:PYTHONUTF8 = "1"
  .venv\Scripts\python -m flet.cli build windows --yes --no-rich-output -o build/windows_release
  ```
- Compile `dist/SabljaFitnessApp-Setup.exe` via Inno Setup 6 (`%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe`):
  ```powershell
  & "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" "/DBuildDir=..\build\windows_release" "installer\setup.iss"
  ```
- Create `dist/SabljaFitnessApp-Portable.zip` from `build/windows_release` if publishing portable archive alongside Setup.

- Microsoft Store: after the Windows build, `.venv\Scripts\python installer\build_msix.py` packages `build/windows_release` into an unsigned `.msix` (version read from `pyproject.toml`).

## Android APK
- First build downloads the JDK + Android SDK (several GB) and accepts SDK licences: get the user's OK first.
  ```powershell
  $env:PYTHONUTF8 = "1"
  .venv\Scripts\python -m flet.cli build apk --module-name mobile_main --arch arm64-v8a --yes --no-rich-output -o build/apk *> build\apk.log
  ```
- Gradle failing with `Unable to establish loopback connection`: `mkdir ~\.gradle\tmp`, then set `$env:JAVA_TOOL_OPTIONS = "-Djdk.net.unixdomain.tmpdir=$HOME\.gradle\tmp"` before building.
- Test builds are signed with this PC's debug key. A different key later means uninstall first (erases app data): back up inside the app beforehand. Keep a release keystore outside the repo.
- Bump `--build-number` for every APK installed over an older one once releases start.

## 3. Smoke-Test Packaged Build
- Launch **without** `VIRTUAL_ENV` set in the environment (an active venv variable can hang the packaged exe on a blank window).
- Verify all-users read-only install safety when seed/DB startup code changed: test in a write-denied folder (`icacls` deny write) and verify `%LOCALAPPDATA%\Sablja Fitness App\app.db` initializes cleanly (Flet's error screen stays alive even on startup crash, so process-alive alone is not proof).

## 4. Publish (Ask User Before Committing / Tagging!)
1. **GitHub Release (`sabljarevic0314/Sablja-Fitness-App`, public):**
   - Tag `vX.Y.Z` and upload **both** `SabljaFitnessApp-Setup.exe` (exact name required by `updates.py` + sha256 verification) and `SabljaFitnessApp-Portable.zip`. The in-app updater reads `GITHUB_API` directly from public releases.
2. **itch.io (`https://sabljarevic.itch.io/sablja-fitness-app`, optional free/PWYW mirror):**
   - Upload new installer/portable zip if mirroring there (page copy lives in `docs/itch_page.md`).
3. **Winget (`Sablja.SabljaFitnessApp`, Inno `Scope: user`, ProductCode `{7C2E5B1A-4F3D-4E8B-9A61-5D0C3B2F8E17}_is1`):**
   - Validate manifest with `winget validate --manifest <dir>` before opening PR to `microsoft/winget-pkgs`.
