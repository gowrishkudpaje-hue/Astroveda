"""Muhurta finder: good dates and time windows for an event.

The rules are the general Panchanga-shuddhi rules found in the classical
muhurta texts (Muhurta Chintamani and the common almanac practice built on
it). For every day in the range the five limbs (tithi, vara, nakshatra,
yoga, karana) and the rising sign (lagna) are calculated from Swiss
Ephemeris positions, split at each change, and every slice is checked:

Always avoided
* Amavasya and the Rikta tithis (Chaturthi, Navami, Chaturdashi).
* Vishti (Bhadra) karana; Vyatipata and Vaidhriti yogas.
* Rahu Kalam, Yamagandam, Gulika Kalam and Dur Muhurta (daytime).
* With a birth chart: Tarabala 3, 5 and 7 (Vipat, Pratyak, Naidhana) and
  Chandrashtama (Moon in the 8th sign from the birth Moon).

Per event
* A list of suitable nakshatras (required).
* Weekdays that are favoured, and some that are avoided.
* Extra tithis to avoid, preferred rising signs.
* Season rules: marriage only while the Sun is in Mesha, Vrishabha,
  Mithuna, Vrishchika, Makara or Kumbha; griha pravesha only in the lunar
  months Vaishakha, Jyeshtha, Magha and Phalguna; neither in an adhika
  (extra) month or while Jupiter or Venus is combust.
* Travel: the weekday "disha shoola" for the chosen direction.

Each surviving window gets a score from the positive factors (favoured
weekday and tithi, good yoga, preferred lagna, Abhijit, personal Tarabala and
Chandrabala). Traditions differ; the result says which rules were used and
that a family priest or astrologer should fix the final time.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from ..engine.constants import NAKSHATRA_SPAN, NAKSHATRAS, SIGNS_SANSKRIT
from ..engine.ephemeris import julian_day_ut, jd_to_datetime, sidereal_ascendant, sidereal_longitude, sun_rise_set
from ..engine.panchang import (
    DUR_MUHURTA, GULIKA_PART, LUNAR_MONTHS, RAHU_PART, VARA_NAMES, YAMA_PART, INAUSPICIOUS_YOGAS, YOGA_NAMES,
    _elongation, _end_of_segment, _karana_name, _moon_lon, _new_moon_before, _sun_lon, _tithi_info, _yoga_angle,
)

MAX_DAYS = 92
MIN_WINDOW_MIN = 20
WEEKDAYS_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
RIKTA = {4, 9, 14}  # tithi number within the paksha
ALWAYS_BAD_YOGAS = {"Vyatipata", "Vaidhriti"}
GOOD_TARAS = {2: "Sampat", 4: "Kshema", 6: "Sadhana", 8: "Mitra", 9: "Parama Mitra"}
BAD_TARAS = {3: "Vipat", 5: "Pratyak", 7: "Naidhana"}
GOOD_CHANDRA = {1, 3, 6, 7, 10, 11}
WEAK_CHANDRA = {4, 12}
# Disha shoola: weekdays (Mon=0) on which travel in a direction is avoided.
DISHA_SHOOLA = {"east": {0, 5}, "west": {6, 4}, "north": {1, 2}, "south": {3}}
FIXED, MOVABLE, DUAL = {1, 4, 7, 10}, {0, 3, 6, 9}, {2, 5, 8, 11}


@dataclass(frozen=True)
class EventRule:
    key: str
    label: str
    nakshatras: frozenset[int]
    good_weekdays: frozenset[int]
    avoid_weekdays: frozenset[int] = frozenset()
    extra_bad_tithis: frozenset[int] = frozenset()  # tithi number in paksha (15 = Purnima)
    good_tithis: frozenset[int] = frozenset({2, 3, 5, 7, 10, 11, 13})
    lagnas: frozenset[int] = frozenset()
    night: bool = False  # windows after sunset too
    sun_signs: frozenset[int] | None = None
    lunar_months: frozenset[int] | None = None  # amanta month index, 0 = Chaitra
    no_adhika: bool = False
    no_combust: bool = False
    notes: tuple[str, ...] = field(default_factory=tuple)


N = {name: i for i, name in enumerate(NAKSHATRAS)}


def _naks(*names: str) -> frozenset[int]:
    return frozenset(N[n] for n in names)


EVENTS: dict[str, EventRule] = {
    "marriage": EventRule(
        "marriage", "Marriage (Vivaha)",
        _naks("Rohini", "Mrigashira", "Magha", "Uttara Phalguni", "Hasta", "Swati", "Anuradha", "Mula",
              "Uttara Ashadha", "Uttara Bhadrapada", "Revati"),
        frozenset({0, 2, 3, 4}), frozenset({1}),
        extra_bad_tithis=frozenset({6, 8, 12}),
        lagnas=frozenset({2, 5, 6, 1, 3, 8, 11}), night=True,
        sun_signs=frozenset({0, 1, 2, 7, 9, 10}), no_adhika=True, no_combust=True,
        notes=("Shashthi, Ashtami and Dvadashi are also avoided.",
               "Marriage season: Sun in Mesha, Vrishabha, Mithuna, Vrishchika, Makara or Kumbha.",
               "Not while Jupiter or Venus is combust, or in an adhika month.",
               "Families usually also check both horoscopes and the couple's Guna Milan or Porutham."),
    ),
    "griha_pravesha": EventRule(
        "griha_pravesha", "Griha pravesha (house warming)",
        _naks("Rohini", "Mrigashira", "Uttara Phalguni", "Chitra", "Anuradha", "Uttara Ashadha",
              "Dhanishta", "Shatabhisha", "Uttara Bhadrapada", "Revati"),
        frozenset({0, 2, 3, 4}), frozenset({1, 6}),
        lagnas=FIXED | DUAL, lunar_months=frozenset({1, 2, 10, 11}), no_adhika=True, no_combust=True,
        notes=("Lunar months Vaishakha, Jyeshtha, Magha or Phalguna (amanta).",
               "Not while Jupiter or Venus is combust, or in an adhika month. Fixed rising signs are preferred."),
    ),
    "travel": EventRule(
        "travel", "Travel (Yatra)",
        _naks("Ashwini", "Mrigashira", "Punarvasu", "Pushya", "Hasta", "Anuradha", "Shravana", "Dhanishta", "Revati"),
        frozenset({0, 2, 3, 4}),
        extra_bad_tithis=frozenset({6, 8, 12, 15}), lagnas=MOVABLE,
        notes=("Shashthi, Ashtami, Dvadashi and Purnima are also avoided.",
               "Pick a direction to apply the weekday disha shoola rule."),
    ),
    "vehicle": EventRule(
        "vehicle", "Buying a vehicle",
        _naks("Ashwini", "Rohini", "Mrigashira", "Punarvasu", "Pushya", "Hasta", "Chitra", "Swati", "Anuradha",
              "Shravana", "Dhanishta", "Shatabhisha", "Revati"),
        frozenset({0, 2, 3, 4}), frozenset({1}),
        extra_bad_tithis=frozenset({8}), lagnas=MOVABLE | FIXED,
        notes=("Ashtami is also avoided.",),
    ),
    "business": EventRule(
        "business", "Starting a business or shop",
        _naks("Ashwini", "Rohini", "Mrigashira", "Pushya", "Uttara Phalguni", "Hasta", "Chitra", "Anuradha",
              "Uttara Ashadha", "Shravana", "Uttara Bhadrapada", "Revati"),
        frozenset({2, 3, 4, 0}), frozenset({1}),
        lagnas=FIXED,
        notes=("Fixed rising signs (Vrishabha, Simha, Vrishchika, Kumbha) are preferred.",),
    ),
    "property": EventRule(
        "property", "Property purchase or bhoomi puja",
        _naks("Rohini", "Mrigashira", "Pushya", "Uttara Phalguni", "Hasta", "Anuradha", "Uttara Ashadha",
              "Shravana", "Uttara Bhadrapada", "Revati"),
        frozenset({0, 2, 3, 4}),
        lagnas=FIXED,
        notes=("Fixed rising signs are preferred.",),
    ),
    "naming": EventRule(
        "naming", "Naming ceremony (Namakarana)",
        _naks("Ashwini", "Rohini", "Mrigashira", "Punarvasu", "Pushya", "Uttara Phalguni", "Hasta", "Chitra",
              "Swati", "Anuradha", "Uttara Ashadha", "Shravana", "Dhanishta", "Shatabhisha", "Uttara Bhadrapada", "Revati"),
        frozenset({0, 2, 3, 4}), frozenset({1, 5}),
        extra_bad_tithis=frozenset({8}),
        notes=("Ashtami is also avoided.",),
    ),
}

COMMON_RULES = [
    "Avoids Amavasya and the Rikta tithis (Chaturthi, Navami, Chaturdashi).",
    "Avoids Vishti (Bhadra) karana and the Vyatipata and Vaidhriti yogas.",
    "Avoids Rahu Kalam, Yamagandam, Gulika Kalam and Dur Muhurta.",
]
PERSONAL_RULES = "With a birth profile: avoids Tarabala 3, 5 and 7 and Chandrashtama (Moon in the 8th sign from your birth Moon)."
NOTE = ("These dates follow general almanac rules. Traditions and families differ, and eclipses, local festivals "
        "and the people's own horoscopes also matter. Please confirm the final time with your family priest or astrologer.")


def _count(frm: int, to: int, n: int) -> int:
    return (to - frm) % n + 1


def _sign_count(frm: int, to: int) -> int:
    return _count(frm, to, 12)


def _combust(jd: float, ayanamsa: str) -> list[str]:
    sun = sidereal_longitude(jd, "sun", ayanamsa)
    out = []
    for planet, orb, label in (("jupiter", 11.0, "Jupiter"), ("venus", 10.0, "Venus")):
        d = abs((sidereal_longitude(jd, planet, ayanamsa) - sun + 180.0) % 360.0 - 180.0)
        if d < orb:
            out.append(label)
    return out


def _lunar_month(jd: float, ayanamsa: str) -> tuple[int, bool]:
    nm_prev = _new_moon_before(jd, ayanamsa)
    nm_next = _new_moon_before(nm_prev + 32.0, ayanamsa)  # the next new moon (a lunar month is ~29.5 days)
    s_prev = int(_sun_lon(nm_prev, ayanamsa) // 30)
    s_next = int(_sun_lon(nm_next, ayanamsa) // 30)
    return (s_prev + 1) % 12, s_prev == s_next


def _cuts(fn, jd_from: float, jd_to: float, span: float, ayanamsa: str) -> list[float]:
    out, t = [], jd_from
    while True:
        end = _end_of_segment(fn, t, span, ayanamsa)
        if end >= jd_to:
            return out
        out.append(end)
        t = end + 1e-7


def _lagna_sign(jd: float, lat: float, lon: float, ayanamsa: str) -> int:
    return int(sidereal_ascendant(jd, lat, lon, ayanamsa)["ascendant"] // 30)


def _lagna_cuts(jd_from: float, jd_to: float, lat: float, lon: float, ayanamsa: str) -> list[float]:
    out = []
    step = 8 / 1440  # 8 minutes; a sign rises in 1.5 to 3 hours in India
    t, cur = jd_from, _lagna_sign(jd_from, lat, lon, ayanamsa)
    while t < jd_to:
        nxt = min(t + step, jd_to)
        s = _lagna_sign(nxt, lat, lon, ayanamsa)
        if s != cur:
            lo, hi = t, nxt
            for _ in range(14):  # ~ 0.03 s
                mid = (lo + hi) / 2
                if _lagna_sign(mid, lat, lon, ayanamsa) == cur:
                    lo = mid
                else:
                    hi = mid
            out.append(hi)
            cur = s
        t = nxt
    return out


@dataclass
class _Slice:
    start: float
    end: float
    ok: bool
    score: int
    good: list[str]
    caution: list[str]
    info: dict


def _local(jd: float, tz: ZoneInfo) -> str:
    return jd_to_datetime(jd).astimezone(tz).isoformat(timespec="minutes")


def _level(score: int) -> str:
    return "excellent" if score >= 80 else "good" if score >= 65 else "fair"


def _day(rule: EventRule, d: date, lat: float, lon: float, tz: ZoneInfo, ayanamsa: str,
         natal_nak: int | None, natal_moon: int | None, direction: str | None) -> dict:
    jd0 = julian_day_ut(datetime.combine(d, time(0, 0), tzinfo=tz).astimezone(timezone.utc))
    sunrise, sunset = sun_rise_set(jd0, lat, lon)
    wd = d.weekday()
    base = {"date": d.isoformat(), "weekday": WEEKDAYS_EN[wd], "vara": VARA_NAMES[wd]}
    if sunrise is None or sunset is None:
        return {**base, "ok": False, "reason": "The Sun does not rise or set normally here on this date."}
    next_sunrise = sun_rise_set(sunrise + 0.01, lat, lon)[0] or sunrise + 1.0

    # ---- whole-day rules
    sun_sign = int(_sun_lon(sunrise, ayanamsa) // 30)
    if rule.sun_signs is not None and sun_sign not in rule.sun_signs:
        return {**base, "ok": False, "season": True,
                "reason": f"Sun in {SIGNS_SANSKRIT[sun_sign]}: outside the traditional season for this event."}
    month = adhika = None
    if rule.lunar_months is not None or rule.no_adhika:
        month, adhika = _lunar_month(sunrise, ayanamsa)
        if rule.no_adhika and adhika:
            return {**base, "ok": False, "season": True, "reason": f"Adhika {LUNAR_MONTHS[month]} (extra lunar month) is avoided."}
        if rule.lunar_months is not None and month not in rule.lunar_months:
            return {**base, "ok": False, "season": True,
                    "reason": f"{LUNAR_MONTHS[month]} masa is outside the traditional months for this event."}
    if rule.no_combust:
        c = _combust(sunrise, ayanamsa)
        if c:
            return {**base, "ok": False, "season": True, "reason": f"{' and '.join(c)} combust (too close to the Sun): traditionally avoided."}

    if wd in rule.avoid_weekdays:
        return {**base, "ok": False, "reason": f"{WEEKDAYS_EN[wd]} is traditionally avoided for this event."}
    if direction and wd in DISHA_SHOOLA[direction]:
        return {**base, "ok": False, "reason": f"Disha shoola: travel {direction} is avoided on {WEEKDAYS_EN[wd]}."}

    end = next_sunrise if rule.night else sunset
    day_len = sunset - sunrise
    bad_periods: list[tuple[float, float, str]] = []
    for name, table in (("Rahu Kalam", RAHU_PART), ("Yamagandam", YAMA_PART), ("Gulika Kalam", GULIKA_PART)):
        s = sunrise + (table[wd] - 1) * day_len / 8
        bad_periods.append((s, s + day_len / 8, name))
    m = day_len / 15
    for k in DUR_MUHURTA[wd]:
        bad_periods.append((sunrise + (k - 1) * m, sunrise + k * m, "Dur Muhurta"))
    midday = sunrise + day_len / 2
    abhijit = (midday - m / 2, midday + m / 2) if wd != 2 else None

    cuts = {sunrise, end}
    for fn, span in ((_elongation, 12.0), (_moon_lon, NAKSHATRA_SPAN), (_yoga_angle, NAKSHATRA_SPAN), (_elongation, 6.0)):
        cuts.update(_cuts(fn, sunrise, end, span, ayanamsa))
    cuts.update(_lagna_cuts(sunrise, end, lat, lon, ayanamsa))
    for a, b, _n in bad_periods:
        cuts.update(x for x in (a, b) if sunrise < x < end)
    if abhijit:
        cuts.update(x for x in abhijit if sunrise < x < end)
    pts = sorted(cuts)

    slices: list[_Slice] = []
    for a, b in zip(pts, pts[1:]):
        if b - a < 1e-6:
            continue
        mid = (a + b) / 2
        el = _elongation(mid, ayanamsa)
        tithi = _tithi_info(el)
        tnum = 15 if tithi["name"] == "Purnima" else 30 if tithi["name"] == "Amavasya" else tithi["number_in_paksha"]
        moon = _moon_lon(mid, ayanamsa)
        nak = int(moon // NAKSHATRA_SPAN)
        moon_sign = int(moon // 30)
        yoga = YOGA_NAMES[int(_yoga_angle(mid, ayanamsa) // NAKSHATRA_SPAN)]
        karana = _karana_name(el)
        lagna = _lagna_sign(mid, lat, lon, ayanamsa)
        info = {"tithi": f"{tithi['paksha'].capitalize()} {tithi['name']}", "nakshatra": NAKSHATRAS[nak], "yoga": yoga,
                "karana": karana, "lagna": SIGNS_SANSKRIT[lagna]}
        bad = [n for (s, e, n) in bad_periods if s <= mid < e]
        ok = (nak in rule.nakshatras and tnum != 30 and not (tnum in RIKTA and tnum != 15)
              and tnum not in rule.extra_bad_tithis and karana != "Vishti" and yoga not in ALWAYS_BAD_YOGAS and not bad)
        good, caution = [], []
        score = 50
        if wd in rule.good_weekdays:
            score += 10; good.append(f"{WEEKDAYS_EN[wd]} is a favoured weekday")
        else:
            caution.append(f"{WEEKDAYS_EN[wd]} is acceptable but not a favoured weekday")
        if tnum in rule.good_tithis or tnum == 15:
            score += 10; good.append(f"{info['tithi']} is a favoured tithi")
        if yoga in INAUSPICIOUS_YOGAS:
            score -= 10; caution.append(f"{yoga} yoga is a weak yoga")
        else:
            score += 5; good.append(f"{yoga} yoga")
        if rule.lagnas and lagna in rule.lagnas:
            score += 10; good.append(f"{SIGNS_SANSKRIT[lagna]} lagna is preferred")
        if abhijit and abhijit[0] <= mid < abhijit[1]:
            score += 5; good.append("Inside Abhijit Muhurta")
        if tithi["paksha"] == "shukla":
            score += 5; good.append("Waxing Moon (Shukla paksha)")
        if a >= sunset:
            caution.append("After sunset")
        if natal_nak is not None:
            tara = _count(natal_nak, nak, 27) % 9 or 9
            if tara in BAD_TARAS:
                ok = False
            elif tara in GOOD_TARAS:
                score += 10; good.append(f"Tarabala: {GOOD_TARAS[tara]} tara for you")
            info["tara"] = tara
        if natal_moon is not None:
            house = _sign_count(natal_moon, moon_sign)
            if house == 8:
                ok = False
            elif house in GOOD_CHANDRA:
                score += 5; good.append(f"Chandrabala: Moon in your {house}{'st' if house == 1 else 'rd' if house == 3 else 'th'} sign")
            elif house in WEAK_CHANDRA:
                score -= 10; caution.append(f"Moon in the {house}th sign from your birth Moon")
        slices.append(_Slice(a, b, ok, min(100, score), good, caution, info))

    # ---- merge neighbouring good slices into windows, one per rising sign (lagna)
    windows: list[list[_Slice]] = []
    for s in slices:
        prev = windows[-1][-1] if windows else None
        if s.ok and prev and abs(prev.end - s.start) < 1e-6 and prev.info["lagna"] == s.info["lagna"]:
            windows[-1].append(s)
        elif s.ok:
            windows.append([s])
    out = []
    for w in windows:
        mins = (w[-1].end - w[0].start) * 1440
        if mins < MIN_WINDOW_MIN:
            continue
        best = max(w, key=lambda s: (s.score, s.end - s.start))
        uniq = lambda key: list(dict.fromkeys(s.info[key] for s in w))
        out.append({
            "start": _local(w[0].start, tz), "end": _local(w[-1].end, tz), "minutes": round(mins),
            "score": best.score, "level": _level(best.score),
            "best_part": {"start": _local(best.start, tz), "end": _local(best.end, tz)},
            "nakshatra": uniq("nakshatra"), "tithi": uniq("tithi"), "lagna": w[0].info["lagna"], "yoga": uniq("yoga"),
            "good": best.good, "caution": list(dict.fromkeys(c for s in w for c in s.caution)),
        })
    out.sort(key=lambda x: (-x["score"], -x["minutes"]))
    if not out:
        return {**base, "ok": False, "reason": "No time on this day passes all the panchanga checks."}
    top = out[:3]
    top.sort(key=lambda x: x["start"])
    best = max(top, key=lambda x: (x["score"], x["minutes"]))
    return {**base, "ok": True, "score": best["score"], "level": best["level"], "windows": top,
            "sunrise": _local(sunrise, tz), "sunset": _local(sunset, tz)}


def find_muhurtas(event: str, start: date, days: int, lat: float, lon: float, tz_name: str, ayanamsa: str = "lahiri",
                  natal_nak: int | None = None, natal_moon: int | None = None, direction: str | None = None) -> dict:
    rule = EVENTS[event]
    tz = ZoneInfo(tz_name)
    days = max(1, min(MAX_DAYS, days))
    good, skipped = [], {}
    season_blocked = 0
    for i in range(days):
        d = start + timedelta(days=i)
        r = _day(rule, d, lat, lon, tz, ayanamsa, natal_nak, natal_moon, direction if event == "travel" else None)
        if r["ok"]:
            good.append(r)
        else:
            skipped[r["reason"]] = skipped.get(r["reason"], 0) + 1
            season_blocked += 1 if r.get("season") else 0
    rules = list(COMMON_RULES) + list(rule.notes)
    if natal_nak is not None:
        rules.append(PERSONAL_RULES)
    return {
        "event": event, "event_label": rule.label, "start": start.isoformat(),
        "end": (start + timedelta(days=days - 1)).isoformat(), "days_checked": days,
        "location": {"latitude": lat, "longitude": lon, "timezone": tz_name},
        "personal": natal_nak is not None, "direction": direction if event == "travel" else None,
        "dates": good,
        "best": sorted(good, key=lambda x: (-x["score"], x["date"]))[:5],
        "skipped": [{"reason": k, "days": v} for k, v in sorted(skipped.items(), key=lambda kv: -kv[1])],
        "season_closed": season_blocked == days,
        "rules": rules, "note": NOTE,
        "settings": {"ayanamsa": ayanamsa, "lunar_month": "amanta", "min_window_minutes": MIN_WINDOW_MIN},
    }
