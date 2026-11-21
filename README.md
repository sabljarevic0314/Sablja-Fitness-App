# Sablja Fitness App

[![Support on Ko-fi](https://img.shields.io/badge/Support%20on-Ko--fi-FF5E5B?logo=ko-fi&logoColor=white)](https://ko-fi.com/sabljarevic)

Free calorie counter, food diary and fitness guide for Windows - no ads, no account, your data stays on your PC.
Built on **official food-composition databases only**
(USDA, Canadian Nutrient File, Ciqual, CoFID, MEXT, Taiwan FDA, FAO/INFOODS and more - 30,000+ foods).

- Log meals by search, recipes, package labels or quick-add kcal
- All official databases download automatically; switch any of them off. Import your own food table
  (CSV, Excel or JSON from any app) by matching its columns
- Goals from BMR/TDEE, calendar coloured by how close each day was to its target
- Weight trend, journal with progress photos, insights
- **Fitness**: calories-burned calculator for 100 activities (walking, running, cycling, swimming,
  sports, gym cardio ...) using MET values from the Compendium of Physical Activities, with a workout log -
  you choose whether workouts add to your daily calorie budget
- **Weight-training guide**: 100 exercises with step-by-step 3D illustrations (real benches, bars,
  dumbbells, cables and machines; working muscles in orange), front/back muscle maps, set logging with
  estimated 1-rep-max progress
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
User data is stored in `%LOCALAPPDATA%\Sablja Fitness App`. The openly licensed food databases come
pre-imported; the remaining ones (FAO/INFOODS tables) download in the background on first start.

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

## Support the app

Sablja Fitness App is free and has no ads. If it helps you, you can support it on
[Ko-fi](https://ko-fi.com/sabljarevic) - or use the heart button in the app.

## Bugs & ideas

Use Settings -> *Report a bug / request a feature* in the app, or open an [issue](../../issues).

## Licence

Free for personal, non-commercial use - see [LICENSE](LICENSE).

## Data licences

Openly licensed food tables (USDA, Canadian Nutrient File, Ciqual, CoFID, MEXT, Taiwan FDA ...) ship
pre-imported under their open licences; the FAO/INFOODS tables (West Africa, Bangladesh, SMILING) are
never redistributed - the app downloads them on your machine, and they are free for private,
non-commercial use with acknowledgement. Attribution for every source is shown in the app.
Exercise figures are rendered with Blender from the CC0 MakeHuman / MPFB base human.
