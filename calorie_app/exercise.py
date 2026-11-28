"""Cardio / activity energy expenditure.

kcal = MET x body weight (kg) x hours   (gross: includes the ~1 MET you'd burn resting anyway)
net  = (MET - 1) x kg x hours           (what exercise adds on top of resting - used for the daily budget)

MET values: Compendium of Physical Activities (Ainsworth et al.; Herrmann et al. 2024 update,
pacompendium.com). Speed / power tables are interpolated between Compendium entries.
Treadmill with incline: ACSM metabolic equations (ACSM's Guidelines for Exercise Testing and
Prescription): walking VO2 = 0.1*S + 1.8*S*G + 3.5, running VO2 = 0.2*S + 0.9*S*G + 3.5
(S in m/min, G = grade as a fraction, VO2 in ml/kg/min; 1 MET = 3.5 ml/kg/min).
Like every MET estimate these are population averages - typically within +-20 % for an individual.
"""

from __future__ import annotations

from dataclasses import dataclass, field

MPH = 1.609344  # km/h per mph

# Input kinds: "level" (pick an intensity), "speed" (km/h table), "power" (watts table), "treadmill" (ACSM)
CATEGORIES = ["Walking & running", "Cycling", "Gym cardio", "Swimming & water", "Sports", "Racket sports",
              "Martial arts & boxing", "Dance & classes", "Mind & body", "Outdoor & winter", "Everyday activity"]


@dataclass(frozen=True)
class Activity:
    key: str
    name: str
    category: str
    icon: str = "DIRECTIONS_RUN"
    kind: str = "level"
    levels: tuple[tuple[str, float], ...] = ()      # (label, MET) for kind == "level"
    table: tuple[tuple[float, float], ...] = ()     # (km/h or watts, MET), ascending
    default: float = 0                               # default speed (km/h) / watts / level index
    aliases: tuple[str, ...] = field(default=())     # extra search words


def _mph(*pairs: tuple[float, float]) -> tuple[tuple[float, float], ...]:
    return tuple((round(mph * MPH, 2), met) for mph, met in pairs)


L = Activity  # brevity for the table below

ACTIVITIES: list[Activity] = [
    # ---- walking & running --------------------------------------------------------------------
    L("walk", "Walking", "Walking & running", "DIRECTIONS_WALK", "speed",
      table=_mph((1.7, 2.3), (2.0, 2.8), (2.5, 3.0), (3.0, 3.5), (3.5, 4.3), (4.0, 5.0), (4.5, 7.0), (5.0, 8.3)),
      default=5.0, aliases=("stroll", "steps")),
    L("walk_uphill", "Hiking / walking uphill", "Walking & running", "TERRAIN",
      levels=(("Hiking, cross-country", 6.0), ("Uphill 1-5 % grade", 5.3), ("Uphill 6-15 % grade", 8.0),
              ("Hiking with 10-20 kg pack", 7.8)), aliases=("trek", "mountain")),
    L("run", "Running", "Walking & running", "DIRECTIONS_RUN", "speed",
      table=_mph((4.0, 6.0), (5.0, 8.3), (5.2, 9.0), (6.0, 9.8), (6.7, 10.5), (7.0, 11.0), (7.5, 11.5),
                 (8.0, 11.8), (8.6, 12.3), (9.0, 12.8), (10.0, 14.5), (11.0, 16.0), (12.0, 19.0), (13.0, 19.8),
                 (14.0, 23.0)),
      default=10.0, aliases=("jog", "jogging")),
    L("steps", "Steps (everyday walking)", "Walking & running", "DIRECTIONS_WALK", "steps", default=8000,
      aliases=("pedometer", "step count", "fitbit", "watch")),
    L("trail_run", "Trail / cross-country running", "Walking & running", "TERRAIN", levels=(("General", 9.0),),
      aliases=("off-road",)),
    L("treadmill", "Treadmill (with incline)", "Walking & running", "DIRECTIONS_RUN", "treadmill", default=5.5),
    L("race_walk", "Race walking", "Walking & running", "DIRECTIONS_WALK", levels=(("General", 6.5),)),
    L("stairs", "Stair climbing (real stairs)", "Walking & running", "STAIRS",
      levels=(("Slow pace", 4.0), ("Fast pace", 8.8), ("Running up stairs", 15.0))),
    # ---- cycling --------------------------------------------------------------------------------
    L("bike", "Cycling (outdoor)", "Cycling", "DIRECTIONS_BIKE", "speed",
      table=_mph((5.5, 3.5), (9.0, 5.8), (11.0, 6.8), (13.0, 8.0), (15.0, 10.0), (17.5, 12.0), (20.0, 15.8)),
      default=18.0, aliases=("bicycle", "road bike", "commute")),
    L("mtb", "Mountain biking", "Cycling", "DIRECTIONS_BIKE",
      levels=(("General", 8.5), ("Uphill, vigorous", 14.0), ("Competitive racing", 16.0))),
    L("ebike", "E-bike", "Cycling", "ELECTRIC_BIKE", levels=(("General", 4.0),)),
    L("stationary_bike", "Stationary bike", "Cycling", "PEDAL_BIKE", "power",
      table=((40, 3.5), (70, 4.8), (95, 6.8), (130, 8.8), (180, 11.0), (235, 14.0)), default=100,
      aliases=("exercise bike", "ergometer")),
    L("spinning", "Spinning / indoor cycling class", "Cycling", "PEDAL_BIKE", levels=(("General", 8.5),),
      aliases=("spin",)),
    # ---- gym cardio -----------------------------------------------------------------------------
    L("elliptical", "Elliptical trainer", "Gym cardio", "FITNESS_CENTER",
      levels=(("Light", 4.6), ("Moderate", 5.0), ("Vigorous", 7.0)), default=1, aliases=("cross trainer",)),
    L("rower", "Rowing machine", "Gym cardio", "ROWING", "power",
      table=((50, 4.8), (100, 7.0), (150, 8.5), (200, 12.0)), default=100, aliases=("erg", "concept2")),
    L("stair_machine", "Stair climber / StairMaster", "Gym cardio", "STAIRS",
      levels=(("Moderate", 6.8), ("Vigorous", 9.0))),
    L("jump_rope", "Jump rope", "Gym cardio", "SPORTS_GYMNASTICS",
      levels=(("Slow (<100 skips/min)", 8.8), ("Moderate (100-120/min)", 11.8), ("Fast (>120/min)", 12.3)),
      default=1, aliases=("skipping",)),
    L("hiit", "HIIT / Tabata", "Gym cardio", "BOLT", levels=(("Moderate", 6.0), ("Vigorous", 8.0)), default=1,
      aliases=("interval",)),
    L("circuit", "Circuit training", "Gym cardio", "FITNESS_CENTER",
      levels=(("Moderate, some cardio", 4.3), ("Vigorous, minimal rest", 8.0))),
    L("crossfit", "CrossFit-style WOD", "Gym cardio", "FITNESS_CENTER", levels=(("General", 8.0),)),
    L("weights", "Weight training", "Gym cardio", "FITNESS_CENTER",
      levels=(("Light / moderate effort", 3.5), ("Moderate / hypertrophy (standard gym)", 5.0),
              ("Vigorous (heavy, short rest)", 6.0)),
      default=1, aliases=("lifting", "strength", "gym")),
    L("bodyweight", "Calisthenics (push-ups, sit-ups, pull-ups)", "Gym cardio", "SPORTS_GYMNASTICS",
      levels=(("Light / moderate", 3.8), ("Vigorous", 8.0))),
    L("burpees", "Burpees / jumping jacks", "Gym cardio", "SPORTS_GYMNASTICS", levels=(("Vigorous", 8.0),)),
    L("battle_ropes", "Battle ropes", "Gym cardio", "FITNESS_CENTER", levels=(("General", 6.0),)),
    L("kettlebell", "Kettlebell swings / circuit", "Gym cardio", "FITNESS_CENTER", levels=(("Vigorous", 9.8),)),
    L("sled", "Sled push / pull", "Gym cardio", "FITNESS_CENTER", levels=(("General", 8.0),)),
    L("ski_erg", "Ski erg", "Gym cardio", "DOWNHILL_SKIING", levels=(("Moderate", 6.8), ("Vigorous", 9.0))),
    # ---- swimming & water --------------------------------------------------------------------
    L("swim_crawl", "Swimming - freestyle", "Swimming & water", "POOL",
      levels=(("Slow (~45 m/min)", 5.8), ("Moderate (~50 m/min)", 8.3), ("Fast (~70 m/min)", 10.0)), default=1,
      aliases=("crawl", "front crawl")),
    L("swim_breast", "Swimming - breaststroke", "Swimming & water", "POOL",
      levels=(("Recreational", 5.3), ("Training / vigorous", 10.3))),
    L("swim_back", "Swimming - backstroke", "Swimming & water", "POOL",
      levels=(("Recreational", 4.8), ("Training / vigorous", 9.5))),
    L("swim_fly", "Swimming - butterfly", "Swimming & water", "POOL", levels=(("General", 13.8),)),
    L("swim_leisure", "Swimming - leisurely / pool play", "Swimming & water", "POOL", levels=(("General", 6.0),)),
    L("aqua_aerobics", "Water aerobics", "Swimming & water", "POOL", levels=(("General", 5.5),)),
    L("water_jog", "Water jogging", "Swimming & water", "POOL", levels=(("General", 9.8),)),
    L("treading", "Treading water", "Swimming & water", "POOL", levels=(("Moderate", 3.5), ("Fast / vigorous", 9.8))),
    L("kayak", "Kayaking", "Swimming & water", "KAYAKING", levels=(("Moderate", 5.0), ("Vigorous", 12.5))),
    L("canoe", "Canoeing / rowing a boat", "Swimming & water", "ROWING",
      levels=(("Light (<4 mph)", 2.8), ("Moderate (4-6 mph)", 5.8), ("Vigorous / racing", 12.0))),
    L("sup", "Stand-up paddleboarding", "Swimming & water", "SURFING", levels=(("General", 6.0),)),
    L("surf", "Surfing", "Swimming & water", "SURFING", levels=(("Body or board, general", 3.0),
                                                                    ("Competitive", 5.0))),
    L("snorkel", "Snorkeling", "Swimming & water", "SCUBA_DIVING", levels=(("General", 5.0),)),
    L("scuba", "Scuba diving", "Swimming & water", "SCUBA_DIVING", levels=(("General", 7.0),)),
    L("waterpolo", "Water polo", "Swimming & water", "POOL", levels=(("General", 10.0),)),
    # ---- team sports ---------------------------------------------------------------------------
    L("football", "Football (soccer)", "Sports", "SPORTS_SOCCER",
      levels=(("Casual", 7.0), ("Competitive match", 10.0)), aliases=("soccer", "futsal")),
    L("basketball", "Basketball", "Sports", "SPORTS_BASKETBALL",
      levels=(("Shooting baskets", 4.5), ("General", 6.5), ("Game", 8.0))),
    L("volleyball", "Volleyball", "Sports", "SPORTS_VOLLEYBALL",
      levels=(("Non-competitive", 3.0), ("Competitive (gym)", 6.0), ("Beach", 8.0))),
    L("handball", "Handball", "Sports", "SPORTS_HANDBALL", levels=(("General", 12.0),)),
    L("hockey", "Ice hockey", "Sports", "SPORTS_HOCKEY", levels=(("General", 8.0), ("Competitive", 10.0))),
    L("field_hockey", "Field hockey", "Sports", "SPORTS_HOCKEY", levels=(("General", 7.8),)),
    L("rugby", "Rugby", "Sports", "SPORTS_RUGBY", levels=(("Touch, non-competitive", 6.3), ("Competitive", 8.3))),
    L("am_football", "American football", "Sports", "SPORTS_FOOTBALL",
      levels=(("Touch / flag", 8.0), ("Competitive", 9.0))),
    L("baseball", "Baseball / softball", "Sports", "SPORTS_BASEBALL", levels=(("General", 5.0),)),
    L("cricket", "Cricket", "Sports", "SPORTS_CRICKET", levels=(("Batting, bowling, fielding", 4.8),)),
    L("frisbee", "Ultimate frisbee", "Sports", "SPORTS", levels=(("General", 8.0),)),
    L("golf", "Golf", "Sports", "GOLF_COURSE",
      levels=(("With a cart", 3.5), ("Walking, pulling clubs", 5.3), ("Walking, carrying clubs", 4.3)),
      default=2),
    L("bowling", "Bowling", "Sports", "SPORTS", levels=(("General", 3.8),)),
    L("darts_billiards", "Billiards / darts", "Sports", "SPORTS", levels=(("General", 2.5),)),
    # ---- racket sports -------------------------------------------------------------------------
    L("tennis", "Tennis", "Racket sports", "SPORTS_TENNIS",
      levels=(("Doubles", 6.0), ("General", 7.3), ("Singles", 8.0))),
    L("padel", "Padel", "Racket sports", "SPORTS_TENNIS", levels=(("General", 6.0),)),
    L("badminton", "Badminton", "Racket sports", "SPORTS_TENNIS", levels=(("Social", 5.5), ("Competitive", 7.0))),
    L("table_tennis", "Table tennis", "Racket sports", "SPORTS_TENNIS", levels=(("General", 4.0),),
      aliases=("ping pong",)),
    L("squash", "Squash", "Racket sports", "SPORTS_TENNIS", levels=(("General", 12.0),)),
    L("racquetball", "Racquetball", "Racket sports", "SPORTS_TENNIS", levels=(("Casual", 7.0),
                                                                              ("Competitive", 10.0))),
    L("pickleball", "Pickleball", "Racket sports", "SPORTS_TENNIS", levels=(("General", 4.5),)),
    # ---- martial arts & boxing -----------------------------------------------------------------
    L("boxing_bag", "Boxing - punching bag", "Martial arts & boxing", "SPORTS_MMA", levels=(("General", 5.5),)),
    L("boxing_spar", "Boxing - sparring", "Martial arts & boxing", "SPORTS_MMA", levels=(("General", 7.8),)),
    L("boxing_ring", "Boxing - competitive bout", "Martial arts & boxing", "SPORTS_MMA", levels=(("General", 12.8),)),
    L("kickboxing", "Kickboxing / Muay Thai", "Martial arts & boxing", "SPORTS_MARTIAL_ARTS",
      levels=(("Class / pads", 7.3), ("Sparring", 10.3))),
    L("martial_arts", "Karate / judo / taekwondo / BJJ", "Martial arts & boxing", "SPORTS_MARTIAL_ARTS",
      levels=(("Slower pace, novice", 5.3), ("Moderate pace", 10.3)), default=1, aliases=("jiu jitsu", "mma")),
    L("wrestling", "Wrestling", "Martial arts & boxing", "SPORTS_KABADDI", levels=(("General", 6.0),)),
    L("fencing", "Fencing", "Martial arts & boxing", "SPORTS", levels=(("General", 6.0),)),
    # ---- dance & classes ------------------------------------------------------------------------
    L("aerobics", "Aerobics class", "Dance & classes", "SPORTS_GYMNASTICS",
      levels=(("Low impact", 5.0), ("High impact", 7.3))),
    L("step_aerobics", "Step aerobics", "Dance & classes", "STAIRS",
      levels=(("4-inch step", 5.5), ("6-8-inch step", 7.5), ("10-12-inch step", 9.5)), default=1),
    L("zumba", "Zumba / dance fitness", "Dance & classes", "NIGHTLIFE", levels=(("General", 6.5),)),
    L("dancing", "Dancing", "Dance & classes", "NIGHTLIFE",
      levels=(("Slow / ballroom", 3.0), ("Fast / disco / folk (kolo)", 7.8), ("Ballet / modern", 5.0)), default=1),
    L("bootcamp", "Boot camp class", "Dance & classes", "SPORTS_GYMNASTICS", levels=(("General", 8.0),)),
    L("barre", "Barre class", "Dance & classes", "SPORTS_GYMNASTICS", levels=(("General", 4.0),)),
    L("gymnastics", "Gymnastics", "Dance & classes", "SPORTS_GYMNASTICS", levels=(("General", 3.8),)),
    # ---- mind & body ----------------------------------------------------------------------------
    L("yoga", "Yoga", "Mind & body", "SELF_IMPROVEMENT",
      levels=(("Hatha / gentle", 2.5), ("Vinyasa / flow", 4.0), ("Power yoga", 4.0), ("Bikram / hot", 3.0)),
      aliases=("stretch",)),
    L("pilates", "Pilates", "Mind & body", "SELF_IMPROVEMENT", levels=(("Mat, general", 3.0),
                                                                       ("Reformer, vigorous", 4.0))),
    L("stretching", "Stretching / mobility", "Mind & body", "SELF_IMPROVEMENT", levels=(("Mild", 2.3),)),
    L("tai_chi", "Tai chi / qigong", "Mind & body", "SELF_IMPROVEMENT", levels=(("General", 3.0),)),
    # ---- outdoor & winter -----------------------------------------------------------------------
    L("climbing", "Rock climbing / bouldering", "Outdoor & winter", "TERRAIN",
      levels=(("Low-moderate difficulty", 5.8), ("High difficulty", 7.5)), aliases=("climb", "boulder")),
    L("ski_downhill", "Skiing - downhill", "Outdoor & winter", "DOWNHILL_SKIING",
      levels=(("Light effort", 4.3), ("Moderate", 5.3), ("Vigorous / racing", 8.0)), default=1),
    L("ski_xc", "Skiing - cross-country", "Outdoor & winter", "NORDIC_WALKING",
      levels=(("Slow / light", 6.8), ("Moderate", 9.0), ("Vigorous", 12.5)), default=1),
    L("snowboard", "Snowboarding", "Outdoor & winter", "SNOWBOARDING", levels=(("Light / moderate", 5.3),
                                                                             ("Vigorous", 8.0))),
    L("skating", "Ice skating", "Outdoor & winter", "ICE_SKATING", levels=(("General", 7.0),
                                                                           ("Speed skating, competitive", 13.3))),
    L("inline", "Inline skating / rollerblading", "Outdoor & winter", "ROLLER_SKATING", levels=(("General", 7.5),)),
    L("skateboard", "Skateboarding", "Outdoor & winter", "SKATEBOARDING", levels=(("General", 5.0),)),
    L("snowshoe", "Snowshoeing", "Outdoor & winter", "SNOWSHOEING", levels=(("Moderate", 5.3), ("Vigorous", 10.0))),
    L("horse", "Horseback riding", "Outdoor & winter", "SPORTS", levels=(("Walking", 3.8), ("Trotting", 5.8),
                                                                         ("General", 5.5))),
    L("nordic_walk", "Nordic walking", "Outdoor & winter", "NORDIC_WALKING", levels=(("General", 4.8),)),
    # ---- everyday activity ----------------------------------------------------------------------
    L("dog_walk", "Walking the dog", "Everyday activity", "PETS", levels=(("General", 3.0),)),
    L("gardening", "Gardening", "Everyday activity", "YARD", levels=(("General", 3.8), ("Digging, heavy", 5.0))),
    L("mowing", "Mowing the lawn (push mower)", "Everyday activity", "GRASS", levels=(("General", 5.5),)),
    L("snow_shovel", "Shoveling snow", "Everyday activity", "AC_UNIT", levels=(("Moderate", 5.3), ("Heavy", 7.5))),
    L("cleaning", "House cleaning", "Everyday activity", "CLEANING_SERVICES",
      levels=(("Light (dusting, tidying)", 2.5), ("General", 3.3), ("Vigorous (scrubbing, moving furniture)", 4.0)),
      default=1),
    L("moving", "Moving house / carrying boxes", "Everyday activity", "LOCAL_SHIPPING", levels=(("General", 5.8),)),
    L("kids", "Playing with children", "Everyday activity", "CHILD_CARE",
      levels=(("Light", 2.8), ("Moderate (walking, running)", 4.0), ("Vigorous", 5.8)), default=1),
    L("diy", "DIY / carpentry", "Everyday activity", "HANDYMAN", levels=(("General", 3.3),)),
    L("wood", "Chopping wood", "Everyday activity", "FOREST", levels=(("General", 4.5),)),
    L("car_wash", "Washing the car", "Everyday activity", "LOCAL_CAR_WASH", levels=(("General", 2.5),)),
]
BY_KEY = {a.key: a for a in ACTIVITIES}


def _interp(table: tuple[tuple[float, float], ...], x: float) -> float:
    """Linear interpolation, clamped... except we extrapolate gently above the top entry for speed."""
    if x <= table[0][0]:
        return table[0][1] * max(0.6, x / table[0][0]) if table[0][0] else table[0][1]
    for (x0, y0), (x1, y1) in zip(table, table[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return table[-1][1]


def acsm_met(speed_kmh: float, incline_pct: float) -> float:
    """ACSM walking (< 6.5 km/h) or running equation; grade from incline %."""
    s = speed_kmh * 1000 / 60  # m/min
    g = max(0.0, incline_pct) / 100
    if speed_kmh < 6.5:
        vo2 = 0.1 * s + 1.8 * s * g + 3.5
    else:
        vo2 = 0.2 * s + 0.9 * s * g + 3.5
    return vo2 / 3.5


STEPS_PER_MIN = 100      # typical walking cadence (~4.5-5 km/h)
STEPS_SPEED_KMH = 4.8


def steps_minutes(steps: float) -> float:
    return steps / STEPS_PER_MIN


def keytel_kcal_per_min(hr: float, kg: float, age: float, sex: str) -> float:
    """Energy expenditure from average heart rate (Keytel et al. 2005, J Sports Sci 23:289-297), kcal/min.
    Valid for exercise heart rates (~90-180 bpm); needs body weight, age and sex."""
    if sex == "female":
        kj = -20.4022 + 0.4472 * hr - 0.1263 * kg + 0.074 * age
    else:
        kj = -55.0969 + 0.6309 * hr + 0.1988 * kg + 0.2017 * age
    return max(0.0, kj / 4.184)


def met_for(activity: Activity, level: int = 0, value: float | None = None, incline: float = 0) -> float:
    """MET for an activity: level index (kind level), speed km/h / watts (speed, power), treadmill, steps."""
    if activity.kind == "steps":
        return _interp(BY_KEY["walk"].table, STEPS_SPEED_KMH)
    if activity.kind == "level":
        return activity.levels[max(0, min(level, len(activity.levels) - 1))][1]
    v = activity.default if value is None else value
    if activity.kind == "treadmill":
        return acsm_met(v, incline)
    return _interp(activity.table, v)


def kcal_burned(met: float, weight_kg: float, minutes: float) -> float:
    """Gross kcal (what fitness trackers usually show)."""
    return met * weight_kg * minutes / 60


def net_kcal(met: float, weight_kg: float, minutes: float) -> float:
    """kcal on top of resting - used when exercise is added to the daily budget."""
    return max(0.0, met - 1) * weight_kg * minutes / 60


def lifting_session_estimate(sets_rows, weight_kg: float, compound_keys: set[str] | None = None) -> dict:
    """Estimate duration and energy burned for logged lifting sets (Compendium 2024 resistance METs).
    Each set averages ~2.5 min (work + rest), plus 5 min warm-up for multi-set sessions."""
    n = len(sets_rows)
    if n == 0 or weight_kg <= 0:
        return {"sets": 0, "minutes": 0, "met": 0.0, "level": 0, "kcal": 0.0, "net_kcal": 0.0}
    minutes = max(5, int(round(((5 if n >= 3 else 0) + n * 2.5) / 5) * 5))
    compound = sum(1 for r in sets_rows if compound_keys and r["exercise_key"] in compound_keys)
    weighted = sum(1 for r in sets_rows if (r["weight_kg"] or 0) > 0)
    comp_ratio = compound / n
    if n >= 16 and comp_ratio >= 0.5 and weighted / n >= 0.5:
        level, met = 2, 6.0
    elif comp_ratio >= 0.3 or weighted / n >= 0.4:
        level, met = 1, 5.0
    else:
        level, met = 0, 3.5
    return {
        "sets": n,
        "minutes": minutes,
        "met": met,
        "level": level,
        "kcal": round(kcal_burned(met, weight_kg, minutes)),
        "net_kcal": round(net_kcal(met, weight_kg, minutes)),
    }


def search(text: str, category: str | None = None) -> list[Activity]:
    t = text.lower().strip()
    out = []
    for a in ACTIVITIES:
        if category and a.category != category:
            continue
        hay = " ".join((a.name, a.category, *a.aliases)).lower()
        if not t or all(w in hay for w in t.split()):
            out.append(a)
    return out


def describe(activity: Activity, level: int, value: float | None, incline: float, imperial: bool) -> str:
    """Short human-readable detail stored with a log row, e.g. '10.0 km/h' or 'Vigorous'."""
    if activity.kind == "level":
        return activity.levels[max(0, min(level, len(activity.levels) - 1))][0]
    v = activity.default if value is None else value
    if activity.kind == "steps":
        return f"{v:,.0f} steps"
    if activity.kind == "power":
        return f"{v:.0f} W"
    speed = f"{v / MPH:.1f} mph" if imperial else f"{v:.1f} km/h"
    return f"{speed}, {incline:g} % incline" if activity.kind == "treadmill" else speed
