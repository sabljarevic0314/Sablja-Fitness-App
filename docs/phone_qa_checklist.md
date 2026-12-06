# Phone app – full button & function checklist

Every control in the Android app (`calorie_app/mobile/`), what it must do, and what is wrong with it today
(from reading the code on 2026-12-04, plus your phone report). **Status:** OK = works as it should ·
BUG = broken or wrong · UX = works but badly designed · MISSING = the Windows app has it, the phone doesn't.
Use it as the acceptance test: an item is done only when it was tapped on a real phone and behaves as "Must".

## 0. Start & setup
| # | Control | Must | Status |
|---|---|---|---|
| 0.1 | First start | Food database ready in seconds, setup opens | OK |
| 0.2 | Setup wizard (Units, About you, Lifestyle, Goal, Water, All set) | Phone-sized, fields fit, Next/Back reachable | PARTLY – long labels shortened; still the desktop card |
| 0.3 | Android back during setup | Goes to previous step | Not checked |

## 1. Bottom bar
| # | Control | Must | Status |
|---|---|---|---|
| 1.1 | Today / Food / Fitness / Progress / More | Switch tab, stay clear of Android's nav bar | OK – Today · Lifting · Cardio · Progress · More; bar height left to Android (check on phone) |
| 1.2 | **Food tab** | Shouldn't exist twice | DONE – tabs are Today · Lifting · Cardio · Progress · More (preview-tested) |
| 1.3 | Android back on a pushed page | Closes that page only | Not checked on phone |

## 2. Today
| # | Control | Must | Status |
|---|---|---|---|
| 2.1 | ‹ / › day arrows, "Today" button | Change day; logging uses that day | OK |
| 2.2 | Tap date | Date picker (Windows has it) | DONE – tap the date → calendar picker (preview-tested) |
| 2.3 | Search bar | Opens Log food for the current meal | OK |
| 2.4 | Summary ring, Goal/Eaten/Burned, macro bars | Correct numbers | DONE – 'added to goal' / 'not in goal' under Burned (preview-tested) |
| 2.5 | Meal row + (×5) | Log food into that meal | OK |
| 2.6 | Tap filled meal → meal page | Lists items | OK |
| 2.7 | Meal page: item | **Edit amount** | DONE – tap item: amount, move meal, delete |
| 2.8 | Meal page: 🗑 | Confirm, remove | OK |
| 2.9 | Meal page: Save as meal / Add saved meal / Copy from yesterday | As on Windows | DONE – meal page buttons |
| 2.10 | "Copy yesterday's food" | Only when today is empty | OK |
| 2.11 | Water − / + glass | Uses glass size, keeps scroll | OK after fix |
| 2.12 | Exercise "Log" | Opens Log activity | OK |
| 2.13 | Tap logged workout | Details, delete, add/remove from budget | DONE – Cardio tab: tap workout → delete / budget |
| 2.14 | Weight Add/Edit → field, Save, Cancel | Number keyboard, saves, updates goal | OK |

## 3. Log food
| # | Control | Must | Status |
|---|---|---|---|
| 3.1 | Back arrow / Android back | Back to Today (from amount: back to search) | OK |
| 3.2 | Search field | Results while typing, real matches first | OK |
| 3.3 | **Meal chips** | All 5 visible at once | DONE – 5 equal buttons (preview-tested) |
| 3.4 | Quick add calories / My own food | Phone-sized dialogs | UX – desktop dialogs, not checked on phone |
| 3.5 | Favourites, Saved meals in the list | As on Windows | DONE – Favorites + Recent groups, Saved meals button |
| 3.6 | Tap a result → amount step | Sensible default portion | OK after fix |
| 3.7 | **Grams field** | Keyboard stays open while typing | DONE – numbers update in place; focus kept typing 9,9,⌫,5 in preview |
| 3.8 | **− / + on portions** | Whole portions (1, 2, 3; ½ allowed) | DONE – whole portions or ½ via amount + Serving picker |
| 3.9 | Portion chips with long names | Readable | DONE – Serving dropdown, short labels |
| 3.10 | oz for imperial users | As on Windows | DONE – oz for imperial |
| 3.11 | ☆ favourite on a food | As on Windows | DONE – ☆ in amount header |
| 3.12 | Log button | Adds, message, back to search | OK |

## 4. Log activity
| # | Control | Must | Status |
|---|---|---|---|
| 4.1 | Search + category chips | Filter list | OK (chips scroll – acceptable, 12 categories) |
| 4.2 | Duration chips / − + | Change minutes | OK |
| 4.3 | Speed / watts / incline / steps / level | Per activity kind | OK in tests; check on phone |
| 4.4 | Heart-rate option (Keytel) | As on Windows | MISSING |
| 4.5 | Day: Today / Yesterday | Logs to that day | OK |
| 4.6 | "Add to my calorie budget" switch | Remembered | OK |
| 4.7 | Log | Saves, message, closes | OK |

## 5. Fitness (to split into Lifting + Cardio)
| # | Control | Must | Status |
|---|---|---|---|
| 5.1 | Week strip | Plan + days actually trained | OK after fix |
| 5.2 | Today's workout rows | Open exercise | OK |
| 5.3 | Start / Continue workout | Opens next unfinished exercise | OK |
| 5.4 | "Log cardio" button, "Cardio & activities" row | Cardio history + logging | DONE – own Cardio tab |
| 5.5 | My program: level switch, program list, Why it works | Saves choice | OK |
| 5.6 | Exercise library: search, muscle chips, open | Works | OK |
| 5.7 | Lifting progress overview (all exercises) | As on Windows | DONE – 'Your progress' on Lifting (preview-tested after logging sets) |

## 6. Exercise (sets)
| # | Control | Must | Status |
|---|---|---|---|
| 6.1 | Weight / reps fields | Number keyboard, keyboard stays open | OK – typed 16 kg into three sets in preview, focus kept |
| 6.2 | Add set / ✕ remove | Works | OK |
| 6.3 | Apply suggested weight | Fills all sets | OK |
| 6.4 | Rest timer 1:00…3:00 | Counts down, message at end | OK in preview; check phone in background |
| 6.5 | Save sets | Saves, ticks exercise, back | OK |
| 6.6 | Pictures strip, muscle map, progress | Visible, on white cards | OK |

## 7. Progress
| # | Control | Must | Status |
|---|---|---|---|
| 7.1 | Week / Month / 3 months | Changes chart + numbers | OK |
| 7.2 | Weight chart | By date, hint until 3 weigh-ins | OK after fix |
| 7.3 | Calendar ‹ › | Change month | OK |
| 7.4 | **Calendar day marks** | Colour + mood + photo + workout | DONE – mood, lifting, cardio, photo marks (preview-tested) |
| 7.5 | Tap a day | Day summary (kcal vs target, mood, workouts, photos) → open log/journal | DONE – day summary → Food log / Journal |
| 7.6 | Streak | As on Windows | DONE – streak tile (preview-tested) |
| 7.7 | Journal & photos | Phone layout | UX – desktop journal; mood/sliders OK, photos fixed |
| 7.8 | Insights | Phone layout | OK – desktop Insights is readable at phone width (preview-checked) |

## 8. More
| # | Control | Must | Status |
|---|---|---|---|
| 8.1 | Your goal card → Goals | Edit goal | UX – long desktop form |
| 8.2 | My foods & recipes | Own foods, recipes, edit, delete | OK (desktop dialogs) |
| 8.3 | Food databases & import | Toggle sources, import | UX – desktop page |
| 8.4 | Back up / Restore / Export | Android save/pick dialogs | Not checked on phone |
| 8.5 | Theme, Units | Switch instantly | OK |
| 8.6 | **"Report a bug or idea" and "About, licences & reset"** | Separate, clear destinations | DONE – Report and About separate (About lists every database + licence); red Reset + Undo last reset under Your data; reset dialog points to Undo, not a PC path (preview-tested) |
| 8.7 | Ko-fi button | Opens browser | Check on phone |
| 8.8 | Reminders | Android notifications | MISSING (Windows-only feature) |

## 9. Added 2026-12-04 (your requests)
| # | Control | Must | Status |
|---|---|---|---|
| 9.1 | Reset my progress + Undo last reset | Live under Progress ("Start over"), not More | DONE (preview-tested) |
| 9.2 | Cardio minutes / steps | Type any number; 15–90 quick picks and −/+ still work | DONE in tests; preview keyboard broke mid-check – **check typing on phone** |
| 9.3 | Weight chart | Trend line only (grey weigh-in line removed) | DONE (preview-tested) |
| 9.4 | My workouts (Lifting tab) | New / edit / delete; name, days, exercises from library or your own, sets × reps, order | DONE in tests; editor + days preview-tested; **check typing the name on phone** |
| 9.5 | My program → "My own workouts" | Week strip + today's card follow your workouts' days | DONE in tests |
| 9.6 | Your own exercise | Sets screen works (no pictures; muscle map from the chosen group) | DONE in tests |

## Still open
- Real-phone checks: Android back on pages and in setup (0.3, 1.3), backup/restore dialogs (8.4), Ko-fi link (8.7), rest timer in background (6.4).
- Desktop-layout pages, usable but not redesigned: setup (0.2), Goals (8.1), Food databases (8.3), Journal (7.7), Quick add / own food dialogs (3.4).
- Not on the phone: heart-rate option (4.4), reminders (8.8).

## Priority order to fix
1. BUGs: 3.7 keyboard closing, 3.8 fractional portions (and check 6.1).
2. Structure: 1.2/5.4 tabs → Today · Lifting · Cardio · Progress · More; 8.6 Reset/About/Report split; 3.3 meal picker.
3. MISSING core: 2.7 edit amount, 2.13 workout delete/budget, 7.4 calendar marks + 7.5 day summary, 2.9/3.5 saved meals & favourites, 3.10 oz.
4. UX of reused desktop pages: setup, goals, journal, insights, databases.
