# Sablja Fitness App — Changelog & Roadmap

## Released & Milestone History

- **Unreleased:** Android test APK with its own phone-first app (`mobile_main.py`, `calorie_app/mobile/`): 5 tabs (Today, Food, Fitness, Progress, More), step-by-step food and activity logging, compact meal buttons, inline weight and water, week strip + today's workout, weight chart + colour calendar; app-storage data folder, mobile file save/pick. Windows screens unchanged.
- **v1.2.2 (2026-11-30):** Faster first-run and normal startup: lazy-loaded tab views and heavy optional imports (`httpx`, `sources`, `reminders`, `PIL`/`openpyxl` views), cached header icon bytes, per-version `seed_synced_version` guard, and direct `seed/foods_seed.db` copy bootstrap on fresh installs (~25 ms instead of temp-copy + 48.5k row insert).
- **v1.2.1 (2026-11-30):** Made repository public and app free (donation-supported via Ko-fi); restored free personal-use proprietary license; routed in-app updates, bug/feature reports, and links back to GitHub releases and issues.
- **v1.2.0 (2026-11-28):** Adaptive TDEE check-in (`nutrition.adaptive_tdee` + Goals card), Copy previous day (Today), Recipe 0.5x/2x scaling, built-in Rest Timer + Auto-Progression (`ui/sets.py`), Weight-lifting calorie estimation from logged sets (`exercise.lifting_session_estimate` + `ui/lifting.py`), fixed 9 3D exercise poses in Blender (`bench_press`, `close_grip_bench`, `incline/decline_bench_press`, `cable_crossover`, `push_up`, `diamond_push_up`, `seated_cable_row`, `overhead_cable_extension`), thread-safe `page.update()` during seed/import, updated `LICENSE` / `README.md` / `settings.py` for paid distribution (removed stale FAO mention), and excluded agent/doc files from packaging.
- **v1.1.1 (2026-11-28):** Fixed v1.1.0 crash on start for all-users installs (`C:/Program Files`): WAL-mode seed couldn't be opened where SQLite cannot create `-shm`. Seed is now built with `journal_mode=DELETE` and always read from a temp copy (`sources._SeedCopy`); startup housekeeping can only toast, never crash.
- **v1.1.0 (2026-11-28):** "My own food" (only name + kcal required, rest optional), boot screen with first-start explanation, FAO tables removed (commercial sale rule), 6 new databases bundled (BLS, Swiss, Norway, Sweden, Denmark, AUSNUT); `sources.sync_seed()` adds new seed databases to existing installs on start.
- **v1.0.2 (2026-11-24):** Night mode release (dark theme `#101010` / `#1B1B1B` + `#FF8A1F` orange highlights).
- **v1.0.1 (2026-11-22):** Reminder notifications fixed (PowerShell quoting) and shown under `Sablja.SabljaFitnessApp` AppUserModelID with app icon; test button reports errors.
- **v1.0.0 (2026-11-21, public launch):** AI + old dark mode removed; Fitness tab (100 cardio activities + 100 illustrated lifting exercises, 12 programs x 3 levels); 3D exercise pictures rebuilt in Blender; anatomy-chart body map; bundled seed DB + retrying downloads; saved meals, lifting sets + e1RM progress, reminders, "Reset my progress", Ko-fi support, Inno Setup installer.
- **v0.2 (2026-11-21):** Desktop layout + window modes, setup wizard, imperial/metric units, diverging calendar with per-day targets, recipes / label foods / quick add, 7+ official databases, journal with photos + compare, Insights.
- **v0.1 (2026-11-20):** Core app, USDA SR Legacy, goals, calendar, import/export, icon.

## Roadmap & Declined Ideas

- **Next (v2 — local branch `ai-v2`):** Restore optional AI assistant (`ai.py`, `ui/ai_dialog.py`, AI cards in `insights`/`goals`/`onboarding`, `anthropic` + `pydantic` deps, credentials in `data/secrets.json` excluded from backups). Invariant: AI never supplies calorie/nutrient numbers—only splits text/photos into items, picks DB candidates, and composes meal ideas from DB foods.
- **Declined by owner (do not add unless asked):** Barcode lookup, body measurements, weekly summary, multi-language translations, auto backups, intermittent fasting.
- **Pending visual verification:** Borderless + fullscreen window modes, photo dialogs, recipe/label dialogs (currently verified via headless UI tests).
