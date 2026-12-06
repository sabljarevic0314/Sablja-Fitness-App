# Sablja Fitness App

[![Support on Ko-fi](https://img.shields.io/badge/Support%20on-Ko--fi-FF5E5B?logo=ko-fi&logoColor=white)](https://ko-fi.com/sabljarevic)

Calorie counter, food diary and fitness guide for Windows (Android test build in progress) - no ads, no subscription, no account, your data stays on your PC.
Built on **official food-composition databases only**
(USDA, Canadian Nutrient File, Ciqual, CoFID, BLS Germany, Swiss, Nordic, Australian, MEXT, Taiwan FDA
and more - 48,000+ foods from 12+ countries).

- Log meals by search, recipes (with 0.5× / 2× scaling), package labels, quick-add kcal, or 1-click Copy previous day
- All official databases ship pre-imported; switch any of them off. Import your own food table
  (CSV, Excel or JSON from any app) by matching its columns
- Goals from BMR/TDEE + **Adaptive TDEE check-in** (learns your real daily burn from intake vs. weight trend)
- Calendar coloured by how close each day was to its target, weight trend, journal with progress photos, insights
- **Fitness**: calories-burned calculator for 100 activities (walking, running, cycling, swimming,
  sports, gym cardio ...) using MET values from the Compendium of Physical Activities, with a workout log -
  you choose whether workouts add to your daily calorie budget
- **Weight-training guide**: 100 exercises with step-by-step 3D illustrations (real benches, bars,
  dumbbells, cables and machines; working muscles in orange), front/back muscle maps, set logging with
  estimated 1-rep-max progress, built-in rest timer, auto-progression suggestions, and lifting calorie estimation
- **12 workout programs, each at Beginner / Intermediate / Advanced**: full body (2 or 3 days), beginner
  machines, home dumbbells, bodyweight / calisthenics, 5×5 strength, upper/lower, power & size,
  push/pull/legs, chest-back / shoulders-arms / legs, body-part split, glutes & legs focus - plus a
  single-muscle-group day. Every program explains who it's for, why it works, its benefits, how to
  progress and deload, and why each day is built the way it is
- Desktop layout on wide windows, phone-style "Mini" mode
- Built-in updater and bug / feature-request form (Settings, gear icon)

## Install

Download **`SabljaFitnessApp-Setup.exe`** from the [latest release](../../releases/latest) and run it
(no admin rights needed). Windows SmartScreen may warn because the installer isn't code-signed:
click *More info* -> *Run anyway*. Later versions install from inside the app: Settings -> Check for updates.
User data is stored in `%LOCALAPPDATA%\Sablja Fitness App`. All food databases come
pre-imported in the installer, so nothing is downloaded after installing.

## Run from source

```bash
python -m venv .venv && .venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python main.py
.venv/Scripts/python -m pytest -q tests
```

## Build the installer

Requires the Flutter SDK, Visual Studio Build Tools (C++ desktop workload) and Inno Setup 6.

```bash
.venv/Scripts/flet build windows        # -> build/windows/
ISCC.exe installer/setup.iss            # -> dist/SabljaFitnessApp-Setup.exe
```

Android APK (test build; needs no Visual Studio):

```bash
.venv/Scripts/flet build apk --module-name mobile_main --arch arm64-v8a   # -> build/apk/
```

The Android app has its own phone-first screens (same food data and calculations) but no reminders or in-app updater yet, and does not sync with the PC - move data with
More -> *Back up everything* / *Restore a backup*.

## Support the app

Sablja Fitness App is free, has no ads and no subscription. If it helps you, you can support development on
[Ko-fi](https://ko-fi.com/sabljarevic) - or use the heart button in the app.

## Bugs & ideas

Use Settings -> *Report a bug / request a feature* in the app, or open an [issue](../../issues).

## Licence

Free for personal, non-commercial use (proprietary) - see [LICENSE](LICENSE).

## Data licences

Openly licensed food tables (USDA, Canadian Nutrient File, Ciqual, CoFID, MEXT, Taiwan FDA ...) ship
pre-imported under their open licences, which allow commercial use with attribution. Tables with a
non-commercial licence (e.g. the FAO/INFOODS tables) are not used. Attribution for every source is shown in the app.
Exercise figures are rendered with Blender from the CC0 MakeHuman / MPFB base human.
