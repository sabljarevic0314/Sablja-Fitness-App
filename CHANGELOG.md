# Sablja Fitness App — Changelog & Roadmap

## Releases

- **v2.0.0 (2026-12-18):** Windows app rebuilt on the phone app's screens (`calorie_app/desktop/`): side menu Today · Lifting · Cardio · Progress · Insights · More, two-column pages, right-hand panel for Log food / exercises / reminders, Mini window = phone layout, Cardio activity library, Lifting week tiles with "Up next". First Android APK (`calorie_app/mobile/`): phone-first logging, lifting week with programs and personal records, cardio reminders. Microsoft Store (MSIX) build has no own update check.
- **v1.2.2 (2026-11-30):** Faster start-up (lazy imports, direct seed DB copy on first run).
- **v1.2.1 (2026-11-30):** Public repository, free personal-use licence, GitHub updates/issues, Ko-fi donations.
- **v1.2.0 (2026-11-28):** Adaptive TDEE, copy previous day, recipe scaling, rest timer + auto-progression, lifting calorie estimate, 9 exercise poses fixed.
- **v1.1.1 (2026-11-28):** Fixed crash on start for all-users installs (read-only seed DB).
- **v1.1.0 (2026-11-28):** "My own food", boot screen, 6 more food databases, FAO tables removed (commercial use).
- **v1.0.x (2026-11-21..24):** Public launch (Fitness tab, 100 cardio + 100 lifting exercises, 12 programs, 3D pictures, body map, reminders, installer); night mode; reminder fixes.
- **v0.1-0.2 (2026-11-20..21):** Core app, goals, calendar, import/export, setup wizard, journal, insights.

## Roadmap & declined ideas

- **Parked idea:** optional AI assistant (`ai-v2` branch, not in 2.0). Invariant: AI never supplies calorie or nutrient numbers.
- **Declined by owner (do not add unless asked):** barcode lookup, body measurements, weekly summary, multi-language translations, auto backups, intermittent fasting.
- **Not yet checked in a real window:** Borderless and Full screen modes.
