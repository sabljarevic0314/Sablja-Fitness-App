# Sablja Calorie Counter

Free calorie counter and food diary for Windows - no ads, no account, your data stays on your PC.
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
- **Weight-training guide**: 100 exercises with step-by-step illustrations (working muscles in orange),
  front/back muscle maps, and weekly plans - full body, beginner machines, home dumbbells, upper/lower,
  push/pull/legs, body-part split, or a single muscle group
- Desktop layout on wide windows, phone-style "Mini" mode
- Built-in updater and bug / feature-request form (Settings, gear icon)

## Install

Download **`SabljaCalorieCounter-Setup.exe`** from the [latest release](../../releases/latest) and run it
(no admin rights needed). Windows SmartScreen may warn because the installer isn't code-signed:
click *More info* -> *Run anyway*. Later versions install from inside the app: Settings -> Check for updates.
User data is stored in `%LOCALAPPDATA%\Sablja Calorie Counter`. On first start the app downloads and
imports USDA SR Legacy, then downloads the other databases in the background (~35 MB, needs internet).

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
ISCC.exe installer/setup.iss            # -> dist/SabljaCalorieCounter-Setup.exe
```

## Bugs & ideas

Use Settings -> *Report a bug / request a feature* in the app, or open an [issue](../../issues).

## Licence

Free for personal, non-commercial use - see [LICENSE](LICENSE).

## Data licences

Food data is downloaded from each publisher on your machine and never redistributed. The FAO/INFOODS
tables (West Africa, Bangladesh, SMILING) are free for private, non-commercial use with acknowledgement.
Attribution for every source is shown in the app.
