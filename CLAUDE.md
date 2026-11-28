# Sablja Fitness App

## Assistant workflow rules
- **Be concise.** No filler or self-talk; save tokens.
- **Flag bugs explicitly** whenever any need special attention.
- **Git commits & releases:** always ask the user before committing. Commit releases once the user says the app is good (or after confirming no bugs remain).
- Keep this file and `GEMINI.md` updated when rules or architecture change so future sessions don't waste tokens re-discovering them.

Windows desktop calorie counter + fitness guide. Python 3.14 + Flet 1.1 (Flutter UI) + SQLite. Desktop layout
on wide windows, phone-style layout in Mini mode / narrow windows. Light + Night theme (see Night mode below).
AI features (Claude) were removed for 1.0 - the code lives on the local git branch `ai-v2` for a 2.0 release.

## Run / test

```bash
python -m venv .venv && .venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python main.py                       # start (first run loads seed/foods_seed.db, then setup wizard)
.venv/Scripts/python tools/build_seed.py           # (re)build seed/foods_seed.db from data/raw - run before flet build
.venv/Scripts/python -m pytest -q tests            # 59 tests; also build every view headlessly (narrow + wide)
.venv/Scripts/python -m calorie_app.sources        # list food databases + import status
.venv/Scripts/python -m calorie_app.sources cnf    # download + import one (keys: see sources/__init__.py)
.venv/Scripts/python -m calorie_app.sources fineli path\to\basic_package_2.zip   # manual-download source
SABLJA_DATA_DIR=<dir> .venv/Scripts/python main.py # run against another data dir (demos/screenshots)
SABLJA_START_VIEW=Fitness:weights:bench_press ...  # open on a page (Today, Fitness[:cardio|weights[:exercise]], ..., Settings)
.venv/Scripts/python tools/preview_figures.py <dir> [filter]  # render exercise figures to PNG sheets to check them
```
If `build/windows` exists, `flet run`/main.py uses that packaged exe as its client - delete it for dev runs.
In VSCodium: F5 "Run Sablja Fitness App", Testing panel for pytest (.vscode/ configs).

## Ground rules (decided with the user)

- **Official food data only.** Nutrient values come from government/university food-composition tables.
  No crowdsourced sources (no Open Food Facts, MyFitnessPal, Nutritionix...). Every food row stores its
  `source` (+ `source_code`) and the UI always shows it. Licence + attribution live in `sources.SOURCES`.
- **(v2, branch ai-v2) The AI never supplies calorie/nutrient numbers.** Claude only splits text/photos into
  items, picks matches among DB candidates and composes meal ideas from DB foods; values come from the DB.
- Log rows **snapshot** kcal/macros at log time, so re-importing foods never rewrites history.
- **Non-database foods (decided 2026-11-20):** allowed only as (a) recipes built from DB foods,
  (b) **own foods** typed in by the user (package label, restaurant info, own notes; widened 2026-11-28: only
  name + calories required, macros/sugar/fibre/salt optional = 0, per serving may omit the weight -> nominal
  100 g "1 serving" portion) - source `Label (user-entered)` (UI: "My own food"), flagged in the UI, and (c) quick-add
  kcal (log row with `food_id NULL`, `grams = 0`), and (d) **user imports (decided 2026-11-21)**: any CSV/
  Excel/JSON table via the column-mapping dialog, stored as source `My import: <name>` - always shown as such,
  switchable and deletable. Nothing else may create food values.
- **Calendar colours (decided 2026-11-20):** diverging. Green within ±10 % of that day's target; over
  10-20 % amber, >20 % red; under 10-30 % light blue, >30 % dark blue + warning icon. Today = outline only,
  "in progress", never rated. Each day is rated against the target that applied on that day (`daily_targets`).
- Never derive kcal from incomplete macros: an imported food without energy is kept only if protein, carbs
  and fat were all analysed (then 4/4/9); otherwise it's skipped (USDA Foundation has partial analyses).

## Food databases (calorie_app/sources/)

| key | label (stored in foods.source - never rename) | foods | notes |
|---|---|---|---|
| usda_sr | USDA SR Legacy | 7,793 | seeded on first run |
| usda_foundation | USDA Foundation | 378 | 2026-04-30 release (2026-10-29 release is missing food.csv) |
| usda_fndds | USDA FNDDS | 5,431 | mixed dishes as eaten; legacy nutrient numbers (208, 203 ...) |
| cnf | Canadian Nutrient File | 5,690 | cp1252 CSVs; portions = conversion factor × 100 g |
| ciqual | Ciqual (France) | 3,403 | English xlsx from Zenodo; decimal commas, '< 0,2', 'traces' |
| cofid | CoFID (UK) | 2,854 | xlsx sheets 1.3 Proximates + 1.4 Inorganics; 'N' = n/a, 'Tr' = 0 |
| fineli | Fineli (Finland) | - | **manual download** (Cloudflare blocks scripts); semicolon CSV, kJ, decimal commas |
| mext | MEXT (Japan) | 2,538 | 2023 values (JP xlsx) + English names from the 2015 English table by food number; 416 keep JP names |
| taiwan | Taiwan FDA | 2,213 | long-format CSV (row per nutrient) in a zip; names "English (中文)"; categories translated |
| bls | BLS (Germany) | 7,140 | BLS 4.0 zip -> one xlsx, cols 'CODE Name [unit/100g]' + origin/reference; group = code letter |
| swiss | Swiss FCDB (Switzerland) | 1,216 | xlsx sheet 'Generic Foods' (branded sheet skipped), header row 3, 'n.d.' |
| norway | Matvaretabellen (Norway) | 2,118 | English JSON API foods.json + food-groups.json; ids Fett/Karbo/Mono+Di/Na; portions |
| frida | Frida (Denmark) | 1,381 | figshare xlsx 'Data_Table' (3 header rows + id row), groups from sheet 'Food' |
| sweden | Livsmedelsverket (Sweden) | ~2,600 | no bulk file: tools/fetch_sweden.py -> data/raw/sweden/livsmedel_en.json (seed only) |
| ausnut | AUSNUT 2023 (Australia) | 3,741 | 3 xlsx: nutrient profiles (kJ), food details (groups), measures (portions) |

**Commercial-use rule (decided 2026-11-28, app is sold on itch.io):** only licences that allow commercial use
(with attribution) may be in the registry. The FAO/INFOODS tables (SMILING, Bangladesh INFS, West Africa WAFCT:
"free for private and non-commercial use") were removed with their parser (infoods.py, recoverable from git
history before 2026-11-28); `sources.purge_removed_sources()` runs on every start and deletes their foods +
data/raw/<key> from older installs (log rows keep snapshots). Re-adding them needs written FAO permission
(copyright@fao.org). Taiwan = Open Government Data Licence v1.0. **Bundling (decided 2026-11-21):** openly licensed sources (`Source.redistributable`: CC0, OGL,
Etalab, CC BY-compatible) ship pre-imported in `seed/foods_seed.db` (tools/build_seed.py, ~9 MB, gitignored,
packaged by flet build) and are copied in on first start (`sources.load_seed`, 0.2 s). Raw files are never
redistributed.
www.canada.ca resets connections from some networks (seen 2026-11-21) -> another reason CNF is bundled;
`download()` retries 3x and raises a readable ConnectionError.
`write()` clamps tiny negatives (-2..0 g, USDA carbs by difference) to 0 and drops implausible rows
(`plausible()`: kcal 0-950, macros <= 112 g - CoFID sugar is 105 g as monosaccharide equivalents).

Not added (decided 2026-11-21, user asked for India/China/Korea):
- **India IFCT 2017**: only a copyrighted NIN PDF; the GitHub CSV is an unofficial transcription -> breaks the
  official-only rule.
- **China**: official tables are print-only; all digital copies are AI/OCR transcriptions -> not official.
  Taiwan FDA covers Chinese cooking instead.
- **Korea (RDA)**: data.go.kr dataset 15137343 ("no usage restrictions") but download needs a logged-in
  account; koreanfood.rda.go.kr has a TLS certificate mismatch (don't bypass). Food names Korean-only.
  Plan: user downloads the CSV/Excel, then write a parser against the real file.
- Kenya 2018 / Malawi 2019: PDF only.

All downloadable sources are fetched automatically in the background on every start until present
(`ui.app.download_missing_sources`; `SABLJA_NO_AUTO_DOWNLOAD=1` disables it for dev). Every source - official,
Recipe, Label, `My import: ...` - has an on/off switch on the Foods page (setting `disabled_sources`, JSON
list of labels); `db.search_foods()` skips disabled sources unless a source filter is given.
Files are cached in `data/raw/<key>/` (names from the URL, or `Source.file_names`). Importer = `parse(paths, progress) -> records`, shared `write()`
upserts on `(source, source_code)` so food ids (favorites, recipes, log links) survive re-imports.
Carbs basis differs: USDA/CNF/MEXT = total by difference (incl. fibre); Ciqual/CoFID/Fineli = available carbs.
**Licence research 2026-11-28 (commercial use, read from the licence texts themselves):**
- Added: BLS 4.0 (CC BY 4.0; docs 9.3 lists "App- und Softwareentwicklung"), Swiss FCDB (downloads page: commercial
  use e.g. "nutrition diary app" allowed with source acknowledgement), Matvaretabellen (mattilsynet.no: CC BY 4.0),
  Frida 5.5 (figshare record + Readme sheet: CC BY 4.0), Livsmedelsverket (CC BY 4.0), AUSNUT 2023 (no own licence
  -> FSANZ site default CC BY 4.0 "for commercial and non-commercial purposes").
- Not usable: NEVO NL (conditions PDF: "not allowed to charge (end)users"), Australia AFCD (FSANZ licence based on
  CC BY-SA: derived databases must carry it, no sublicensing/restrictive terms), BEDCA ES (commercial needs
  authorisation), TBCA BR (paid), FAO/INFOODS (non-commercial).
- Licence OK but no bulk download: Singapore SG FoodID (HPB licence allows commercial use + redistribution with a
  conspicuous notice and licence link) - data only via the site's internal API; pulling it in bulk was refused,
  would need a bulk file from HPB. Korea MFDS: "no usage restrictions" but API key / Korean names.
- No licence found: Mexico CONABIO (JS-only site), Iceland ISGEM, Estonia NutriData, Portugal INSA, Italy CREA,
  Czech, Philippines, Malaysia, Indonesia, Israel; EFSA's open EU FCDB was due mid-2026, not published yet.
- Fineli (CC BY 4.0) could ship in the seed too: put Basic package 2 zip in data/raw/fineli/ before build_seed.
Balkan dishes (sarma, burek, ćevapi) are in none of them -> recipes.

## Layout

```
main.py                      entry -> calorie_app.ui.app.main
calorie_app/
  config.py                  data paths (SABLJA_DATA_DIR / %LOCALAPPDATA% when packaged), meals, version, repo, donate links
  db.py                      schema + versioned MIGRATIONS (PRAGMA user_version) + all queries
  sources/                   official DB registry/download/writer + one parser per source (_util: num(), ArchiveFiles)
  nutrition.py               BMR/TDEE/targets, classify_day (diverging), day_score, lifestyle->activity, weight trend
  insights.py                rule-based insights, typical_portion(), what_can_i_eat()
  units.py                   kg/lb/stone, cm/ft-in, g/oz (storage is always metric)
  photos.py                  journal photos -> data/photos/YYYY-MM/ (re-encoded JPEG, EXIF stripped, thumbnails)
  data_io.py                 foods/log CSV+JSON export/import; backup/restore .zip (app.db + photos) or .db
  food_import.py             any food table -> records: read_table (csv/xlsx/json), guess_mapping, convert (kJ, salt,
                             sodium unit, per serving), import_records (sources.write under 'My import: ...')
  exercise.py                cardio: 100 activities, Compendium METs (level / speed / watts tables), ACSM treadmill
  lifting.py                 100 lifting exercises (old 2D poses = fallback only), muscles, programs: 12 programs x
                             3 levels (LEVELS / LEVEL_GUIDE) written once as DayPlan(Slot(key, role, min_level,
                             beginner=, advanced=, sets=)); Program.plan(level) -> (days, schedule). Each program
                             and day has who/why/benefits text. Setting lifting_level.
  figure.py                  2D figure engine: Pose (joint angles; side/front/back view) -> joints -> primitives; props
  body.py                    anatomy-chart bodies: width profiles -> silhouettes; muscle shapes in bone space (t, s)
                             always outlined, filled orange/peach when targeted; Catmull-Rom smoothing; hands, heads
  reminders.py               custom reminders: due(), Windows toast (PowerShell -EncodedCommand) under our own AppUserModelID
                             Sablja.SabljaFitnessApp (HKCU\Software\Classes\AppUserModelId: name + icon copied to
                             data dir), start-with-Windows (Run key)
  bodymap.py                 muscle map = the user's reference chart (assets/bodymap, built by tools/build_bodymap.py)
                             recoloured per exercise; region ids -> muscles in bodymap_regions.py
  figure_png.py              step pictures, first match wins: assets/exercises3d/<key>_<step>.png (complete 3D scene,
                             put on white) -> assets/exercises/<key>.png (3-panel art) -> drawn 2D figure
  updates.py                 GitHub-release updater (sha256-verified installer download) + issue-report URLs
  ui/
    app.py                   Shell: window modes, NavigationRail (wide) / NavigationBar (narrow), wizard, seeding
    common.py                AppContext (wide flag, current_targets() snapshots today), DAY_COLORS, layout helpers
    onboarding.py            setup wizard (units, body, lifestyle, goal, water, summary)
    profile_form.py          form shared by wizard + Goals (state kept metric; no callbacks while building)
    today.py / add_food.py / custom_foods.py (label food, recipe, quick add)
    fitness.py               Fitness tab = SegmentedButton: cardio.py (calculator, log, budget switch) /
                             lifting.py (program week, today's workout, library, exercise dialog)
    sets.py                  log sets (weight × reps, prefilled from last session), e1RM (Epley) chart, progress card
    calendar_view.py         month grid + day panel (food, workouts, journal stats + notes, photos, compare)
    journal.py               journal + shared photo_tile / view_photo / compare_photos dialogs
    insights.py              what-can-I-eat, rules, week vs week, calorie sources, nutrition quality, patterns, activity
    foods.py / import_dialog.py  databases with switches, own data, column-mapping import, export/backup
    goals.py
    settings.py              gear icon in the header (not a nav tab): reminders, updates, report bug/feature, donate, about,
                             reset progress (data_io.reset_progress: zip backup to <data>/backups first, wipes
                             PROGRESS_TABLES + photos; optional profile reset re-runs the wizard)
                             (sidebar 'Support the app' opens it with the Support card first)
tests/test_core.py, test_fitness.py, test_sources.py (real-file tests skip if data/raw is missing)
installer/setup.iss          Inno Setup script -> dist/SabljaFitnessApp-Setup.exe (fixed name = update asset)
tools/blender/               3D exercise pictures: Blender 5.3 + MPFB extension (CC0 human). Rebuilt 2026-11-21 after
                             user feedback (broken limbs, invisible arms, flat 2D equipment, missing machines):
                             rig3d.py = posing in 3D (ex frame: x forward, y left, z up, metres; pelvis + pitch/roll,
                             spine/neck flexion, shoulder girdle, analytic two-bone IK with an elbow/knee pole so
                             limbs only bend the anatomical way, grip correction until the closed hand sits on the
                             bar, palm direction -> forearm twist, warnings for unreachable targets);
                             equipment3d.py = real-proportion 3D bars/plates/dumbbells/benches/racks/cables/machines;
                             exercises3d.py = one scene per exercise (camera az/el + 3 step functions (P, E));
                             render_exercises.py = toon shading + Freestyle outlines (inner contours keep arms
                             visible over the body), floor disc, one camera framing per exercise. Render:
                             "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b --python
                             tools/blender/render_exercises.py -- [keys] [--exact] [--k 2] [--out dir]  (~3 s/step,
                             prints PROBLEMS - fix those in the specs), then .venv/Scripts/python tools/blender/shrink.py
                             Check renders by eye (contact sheets) against real exercise references, every time.
tools/exercise_prompts.py    docs/exercise_prompts.md - Gemini prompts per exercise ([--missing])
tools/preview_figures.py     contact sheets of every exercise step (check drawings by eye after edits)
tools/make_icon.py           generates assets/icon.png + icon.ico ("Sablja" = sabre-skewer across an S)
data/                        app.db, raw/, photos/ - all gitignored (packaged app: %LOCALAPPDATA%)
```

## Domain rules

- Meals (DB keys, don't rename): `breakfast, snack1, lunch, snack2, dinner`.
- Target = BMR (Mifflin-St Jeor) × activity + rate × 7700 / 7; floor 1500 (m) / 1200 (f) unless manual
  override; rate clamped ±1 kg/week. Activity comes from lifestyle answers (job + training days + steps,
  snapped to the 5 standard levels) but stays editable.
- `ctx.current_targets()` computes targets AND snapshots today's into `daily_targets` (startup, goal save, weigh-in).
- Day score 0-100: calories 70 (linear to 0 at 30 % off) + water 20 + weigh-in 10. Streak = consecutive
  completed days that were on/over/under (not very_over/very_under/none).
- Weight trend: EMA alpha 0.1/day. Chart includes the goal line only if within 3 kg of the data range.
- Exercise: kcal = MET × kg × h (gross, shown); net = (MET-1) × kg × h. Optional average heart rate switches to
  the Keytel 2005 formula (stored as an effective MET). Steps: 100 steps/min at 4.8 km/h walking MET.
  Weight-plan "Log this workout" estimates minutes = 10 + 2.5 × total sets. Each exercise_log row snapshots
  MET/weight/kcal and has `in_budget` (default from setting exercise_in_budget, off). `db.exercise_credit()`
  adds net kcal of in-budget workouts to that day's target in Today, Calendar and Insights.
- Lifting figures: side view faces right; angles absolute (0 down, 90 forward, 180 up). Use IK targets
  (hand=/ankle=, abend/kbend pick the elbow/knee side) rather than raw angles where a bar path matters.
  Sideways movements (raises, flys, pull-downs from behind) use view="front"/"back". After changing poses run
  tools/preview_figures.py and look at the sheets; test_fitness checks every joint stays on the canvas.
- **Night mode (2026-11-24, user's choice: black + orange + white):** setting `theme` = light / dark / system
  ("Auto"); moon/sun button in the header + Appearance card in Settings. `common.night_theme()` = near-black
  #101010 (not pure #000 - halation), cards #1B1B1B, text #EDEDED, orange #FF8A1F with black on-orange text.
  Colour rules so both themes work: `ACCENT` = `ft.Colors.PRIMARY` (teal light / orange night) - text on an ACCENT
  background uses `ON_ACCENT`, never WHITE; prefer theme colours (ON_SURFACE, ERROR ...) over fixed ones; exercise
  pictures + body map sit on white cards in both themes (captions `PAPER_TEXT`); calendar tiles have explicit text
  colours. The native Windows title bar is darkened via DWM (`AppContext.sync_title_bar`). Check both themes by eye.
- Window modes (settings.window_mode): mini 460×900, normal 1320×880, borderless (custom drag bar + window
  buttons), fullscreen (Esc exits); "always on top" toggle. Wide layout at page width >= 1000 px.

## AI (v2 - branch `ai-v2`, not in 1.0)

- Restoring it: ai.py, ui/ai_dialog.py, AI cards in insights/goals/onboarding, anthropic + pydantic deps.
  Default model claude-opus-5-5; credentials in data/secrets.json (never in backups). Untested live (no key).

## Flet 1.x gotchas (API differs from 0.2x tutorials)

- `ft.run(main)`; dialogs `page.show_dialog()` / `page.pop_dialog()`; SnackBar is a dialog.
- FilePicker is a service (`page.services.append`), `await fp.pick_files()/save_file()` return directly.
- Dropdown: `on_select`, `ft.DropdownOption(key, text)`. Classes: `ft.Padding.symmetric`, `ft.Border.all`,
  `ft.Alignment.CENTER`, `ft.BoxFit`. Images: pass bytes to `ft.Image(src=...)` (paths are unreliable).
- **Never put an `expand=True` child in a `Row(wrap=True)`** - renders as a grey error box.
- `max_width` on a Container inside a Row is ignored with expand; use `ResponsiveRow` + `col={...}`.
- No built-in charts; weight chart = positioned Containers in a Stack.
- Long work: `async def` handler + `await asyncio.to_thread(...)`, then `page.update()`.
- **Async handlers must be passed directly** (`on_click=self._async_fn`) or via
  `lambda e: page.run_task(self._async_fn, arg)`. `lambda e: self._async_fn(arg)` silently does nothing
  (the coroutine is never awaited) - this broke Download/Export/Check-for-updates once.

## Release / packaging

- Repo: github.com/sabljarevic0314/Sablja-Fitness-App (private). Licence = proprietary personal-use
  (same as Sablja Manga Reader). Donation links: `config.DONATE_LINKS` = Ko-fi https://ko-fi.com/sabljarevic (paid out to PayPal), heart button + Settings, README badge, .github/FUNDING.yml.
- In-app update check: reads public `version.json` gist (`cc631a2e9fca2314ae47d752f7635a7a`, `config.VERSION_URL` —
  no code/binaries) and opens `config.ITCH_URL` so buyers update via itch.io without exposing the private repo.
  On each release, update the gist with `gh gist edit cc631a2e9fca2314ae47d752f7635a7a <version.json>`.
  Bug reports copy formatted diagnostics to clipboard and open `config.ITCH_URL`.
- Version lives in 3 places: `config.APP_VERSION`, `pyproject.toml`, `installer/setup.iss` - bump together.
- Build: Developer Mode must be on (Flutter plugin symlinks). In Git Bash set `PYTHONUTF8=1` or flet's
  rich output crashes on cp1252: `PYTHONUTF8=1 .venv/Scripts/flet build windows --yes --no-rich-output`,
  then `ISCC.exe installer/setup.iss`. Release: tag `vX.Y.Z`, attach `SabljaFitnessApp-Setup.exe`
  (the updater matches that exact asset name and requires GitHub's sha256 digest).
- Build pitfalls (seen 2026-11-21): the `flet` launcher prints nothing in Git Bash -> use
  `PYTHONUTF8=1 .venv/Scripts/python -m flet.cli build windows --yes --no-rich-output`. A running dev app
  locks build/windows (it is used as the dev client) -> build with `-o build/windows_release` and compile with
  `MSYS_NO_PATHCONV=1 ISCC.exe '/DBuildDir=..\build\windows_release' 'installer\setup.iss'` (ISCC lives in
  %LOCALAPPDATA%\Programs\Inno Setup 6). After the folder rename, delete build/flutter/build (stale CMake cache).
  Boot screen (spinner + first-start explanation) = `[tool.flet.boot_screen.flet]` in pyproject.toml; without it
  the window is blank until Python is up (first start after install is slow: Defender scans ~1,900 files).
  Smoke-test the packaged exe WITHOUT `VIRTUAL_ENV` set (the dev shell's venv var makes it hang on a blank window).
- Distribution (2026-11-22): GitHub releases (updater source), itch.io https://sabljarevic.itch.io/sablja-fitness-app
  ($0 or donate; page text in docs/itch_page.md - upload the new exe there too), AlternativeTo (submitted),
  winget `Sablja.SabljaFitnessApp` (PR microsoft/winget-pkgs#486120; schema 1.28, InstallerType inno, Scope user,
  ProductCode `{7C2E5B1A-4F3D-4E8B-9A61-5D0C3B2F8E17}_is1`). Every release needs a new winget manifest PR
  (new version folder, InstallerUrl + InstallerSha256) - `winget validate --manifest <dir>` before submitting.
- Packaged app: data in %LOCALAPPDATA%\Sablja Fitness App (detected via FLET_APP_STORAGE_DATA);
  renamed from "Sablja Calorie Counter" on 2026-11-21 (repo Sablja-Calorie-Counter -> Sablja-Fitness-App): config moves
  the old %LOCALAPPDATA% folder on first start; installer keeps the same AppId so it upgrades the old install;
  installer writes HKCU|HKLM\Software\SabljaFitnessApp\InstallDir -> enables in-app install.

## Status / roadmap

- v0.1 (2026-11-20): core app, USDA SR Legacy, goals, calendar, AI logging, import/export, icon.
- v0.2 (2026-11-21): desktop layout + window modes, setup wizard, units (lb/stone/oz/ft), diverging calendar
  with per-day targets, recipes / label foods / quick add, 7 official databases (+ Fineli manual), journal
  with photos + progress comparison, Insights (rules, what-can-I-eat, AI meal idea, AI coach).
- 2026-11-21: + Taiwan FDA, SMILING (SE Asia), Bangladesh, FAO West Africa -> 11 databases, 32,325 foods;
  plausibility filter in sources.write().
- v1.0.0 (2026-11-21, first public release): AI + dark mode removed; Fitness tab (cardio calculator with 100
  activities + log + optional budget credit; weight-training guide with 100 illustrated exercises, 6 programs +
  single-muscle focus); Settings (updater, bug/feature report, donate, about); installer; packaged build.
- 2026-11-21 (after user testing): human body silhouettes for exercise figures (body.py) at 2x resolution;
  column-mapping food import; all databases auto-downloaded + on/off switches; calendar day panel with
  workouts/journal/photos/compare; richer Insights; cardio heart-rate (Keytel), steps, day picker, recents;
  fixed async-lambda buttons.
- 2026-11-21 (2nd round): anatomy-chart figures (user's reference image), bundled seed DB + retrying downloads,
  date picker on Today/Journal, sidebar Support button, saved meals, lifting sets + e1RM progress, reminders
  (migration v4: saved_meals, saved_meal_items, workout_sets, reminders).
- User declined (2026-11-21): barcode lookup, body measurements, weekly summary, language, auto backups, fasting.
- v1.1.0 (2026-11-21): 3D exercise pictures rebuilt (see tools/blender), 12 programs x 3 levels with
  explanations, Ko-fi (config.DONATE_LINKS, .github/FUNDING.yml).
- Released publicly as **v1.0.0** (2026-11-21, user's choice - the 1.1.0 number was never published): all of the
  above + "Reset my progress" in Settings.
- v1.0.1 (2026-11-22): reminder notifications fixed (PowerShell quoting broke every toast) and shown as
  "Sablja Fitness App" with its icon; test button reports errors.
- 2026-11-24: Night mode (dark theme, orange highlights).
- v1.0.2 (2026-11-24): Night mode release.
- v1.1.0 (2026-11-28): 'My own food' (name + kcal, rest optional), boot screen with first-start explanation,
  FAO tables removed (app is sold), 6 new databases (BLS, Swiss, Norway, Sweden, Denmark, AUSNUT) bundled;
  `sources.sync_seed()` adds new seed databases to existing installs on start.
- v1.1.1 (2026-11-28): fix v1.1.0 crash on start for all-users installs (C:/Program Files): the WAL-mode seed
  couldn't be opened where SQLite may not create -shm. Seed is now built with journal_mode=DELETE and always
  read from a temp copy (`sources._SeedCopy`); startup housekeeping can only toast, never crash.
  Release check: install silently to a write-denied dir (icacls /deny) and inspect app.db - 'process alive'
  proves nothing (Flet's error screen keeps it running).
- v1.2.0 (2026-11-28): Adaptive TDEE check-in (`nutrition.adaptive_tdee` + Goals card),
  Copy previous day (Today), Recipe 0.5x/2x scaling, built-in Rest Timer + Auto-Progression (`ui/sets.py`),
  Weight-lifting calorie estimation from logged sets (`exercise.lifting_session_estimate` + `ui/lifting.py`),
  fixed 9 3D exercise poses in Blender (`bench_press`, `close_grip_bench`, `incline/decline_bench_press`,
  `cable_crossover`, `push_up`, `diamond_push_up`, `seated_cable_row`, `overhead_cable_extension`),
  thread-safe `page.update()` during seed/import, updated `LICENSE` / `README.md` / `settings.py` for paid
  distribution (removed stale FAO mention), and excluded `GEMINI.md`/`docs`/`assets/bodymap/reference.png`
  from packaging.
- Next ideas: v2 = AI back.
- Not visually verified yet: borderless + fullscreen modes, photo dialogs, recipe/label dialogs (constructed in tests only).
