"""Panchangam: the five limbs of the Hindu day plus sunrise-based periods.

Everything is computed from Swiss Ephemeris positions:

* Tithi   = (Moon - Sun) / 12°   -> 30 tithis
* Nakshatra = sidereal Moon / 13°20'
* Yoga    = (sidereal Sun + sidereal Moon) / 13°20' -> 27 yogas
* Karana  = (Moon - Sun) / 6°    -> 60 half-tithis (4 fixed + 7 movable x 8)
* Vara    = weekday; the Hindu day runs from sunrise to the next sunrise.

Values are reported as they stand at local sunrise, with the time each one
ends (found by bisection on the ephemeris, accurate to a few seconds).
Rahu Kalam, Yamagandam and Gulika Kalam split sunrise-to-sunset into eight
parts using the standard weekday table. Lunar months use the amanta system
(new moon to new moon, named from the Sun's sidereal sign at the new moon),
with the purnimanta name also given for North Indian users.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import swisseph as swe

from .constants import NAKSHATRAS, NAKSHATRA_SPAN, SIGNS
from .ephemeris import AYANAMSAS, _flags, _lock, ephemeris_source, jd_to_datetime, julian_day_ut, sidereal_positions, sun_rise_set

TITHI_NAMES = [
    "Pratipada", "Dvitiya", "Tritiya", "Chaturthi", "Panchami", "Shashthi", "Saptami", "Ashtami",
    "Navami", "Dashami", "Ekadashi", "Dvadashi", "Trayodashi", "Chaturdashi",
]
YOGA_NAMES = [
    "Vishkumbha", "Priti", "Ayushman", "Saubhagya", "Shobhana", "Atiganda", "Sukarma", "Dhriti", "Shula",
    "Ganda", "Vriddhi", "Dhruva", "Vyaghata", "Harshana", "Vajra", "Siddhi", "Vyatipata", "Variyana",
    "Parigha", "Shiva", "Siddha", "Sadhya", "Shubha", "Shukla", "Brahma", "Indra", "Vaidhriti",
]
# Yogas traditionally avoided for new undertakings.
INAUSPICIOUS_YOGAS = {"Vishkumbha", "Atiganda", "Shula", "Ganda", "Vyaghata", "Vajra", "Vyatipata", "Parigha", "Vaidhriti"}
MOVABLE_KARANAS = ["Bava", "Balava", "Kaulava", "Taitila", "Gara", "Vanija", "Vishti"]
LUNAR_MONTHS = [
    "Chaitra", "Vaishakha", "Jyeshtha", "Ashadha", "Shravana", "Bhadrapada",
    "Ashvina", "Kartika", "Margashirsha", "Pausha", "Magha", "Phalguna",
]
# Tamil solar months by the Sun's sidereal sign (Mesha -> Chithirai).
TAMIL_MONTHS = ["Chithirai", "Vaikasi", "Aani", "Aadi", "Avani", "Purattasi", "Aippasi", "Karthigai", "Margazhi", "Thai", "Maasi", "Panguni"]
# Malayalam (Kollam) solar months by the Sun's sidereal sign (Simha -> Chingam).
MALAYALAM_MONTHS = ["Medam", "Edavam", "Mithunam", "Karkidakam", "Chingam", "Kanni", "Thulam", "Vrischikam", "Dhanu", "Makaram", "Kumbham", "Meenam"]
SAMVATSARAS = [
    "Prabhava", "Vibhava", "Shukla", "Pramoda", "Prajapati", "Angirasa", "Shrimukha", "Bhava", "Yuva", "Dhatri",
    "Ishvara", "Bahudhanya", "Pramathi", "Vikrama", "Vrisha", "Chitrabhanu", "Svabhanu", "Tarana", "Parthiva", "Vyaya",
    "Sarvajit", "Sarvadhari", "Virodhi", "Vikriti", "Khara", "Nandana", "Vijaya", "Jaya", "Manmatha", "Durmukhi",
    "Hevilambi", "Vilambi", "Vikari", "Sharvari", "Plava", "Shubhakrit", "Shobhakrit", "Krodhi", "Vishvavasu", "Parabhava",
    "Plavanga", "Kilaka", "Saumya", "Sadharana", "Virodhikrit", "Paridhavi", "Pramadicha", "Ananda", "Rakshasa", "Nala",
    "Pingala", "Kalayukti", "Siddharthi", "Raudra", "Durmati", "Dundubhi", "Rudhirodgari", "Raktakshi", "Krodhana", "Akshaya",
]
assert len(SAMVATSARAS) == 60 and len(YOGA_NAMES) == 27
VARA_NAMES = ["Somavara", "Mangalavara", "Budhavara", "Guruvara", "Shukravara", "Shanivara", "Ravivara"]  # Python weekday() order
VARA_LORDS = ["moon", "mars", "mercury", "jupiter", "venus", "saturn", "sun"]
# 1-based eighth of daytime, indexed by Python weekday (Mon=0 .. Sun=6).
RAHU_PART = [2, 7, 5, 6, 4, 3, 8]
YAMA_PART = [4, 3, 2, 1, 7, 6, 5]
GULIKA_PART = [6, 5, 4, 3, 2, 1, 7]
# Dur muhurta: weekday table of daytime muhurtas (1-based), common North Indian practice.
DUR_MUHURTA = {6: [14], 0: [9, 12], 1: [4], 2: [8], 3: [6, 12], 4: [4, 9], 5: [1, 2]}
RITUS = ["Vasanta", "Grishma", "Varsha", "Sharad", "Hemanta", "Shishira"]


# ---------------------------------------------------------------- raw angles
def _sun_moon(jd: float, ayanamsa: str) -> tuple[float, float]:
    """Sidereal Sun and Moon longitudes."""
    with _lock:
        swe.set_sid_mode(AYANAMSAS[ayanamsa])
        f = _flags()
        s = swe.calc_ut(jd, swe.SUN, f)[0][0] % 360.0
        m = swe.calc_ut(jd, swe.MOON, f)[0][0] % 360.0
    return s, m


def _elongation(jd: float, ayanamsa: str) -> float:
    s, m = _sun_moon(jd, ayanamsa)
    return (m - s) % 360.0


def _yoga_angle(jd: float, ayanamsa: str) -> float:
    s, m = _sun_moon(jd, ayanamsa)
    return (s + m) % 360.0


def _moon_lon(jd: float, ayanamsa: str) -> float:
    return _sun_moon(jd, ayanamsa)[1]


def _sun_lon(jd: float, ayanamsa: str) -> float:
    return _sun_moon(jd, ayanamsa)[0]


def _end_of_segment(fn, jd: float, span: float, ayanamsa: str, max_days: float = 3.0) -> float:
    """Time (JD) when fn() next crosses a multiple of `span` after jd.
    fn is monotonic increasing (mod 360) over a few days for these quantities."""
    start = fn(jd, ayanamsa)
    target = (int(start // span) + 1) * span  # may be 360 -> wraps to 0
    def passed(x: float) -> bool:
        v = fn(x, ayanamsa)
        d = (v - start) % 360.0
        return d >= (target - start) - 1e-9
    step = 0.25
    lo, hi = jd, jd + step
    while not passed(hi):
        lo, hi = hi, hi + step
        if hi - jd > max_days:
            raise RuntimeError("segment end not found")
    for _ in range(40):  # ~ 0.25 d / 2^40, far below a second
        mid = (lo + hi) / 2
        if passed(mid):
            hi = mid
        else:
            lo = mid
    return hi


def _new_moon_before(jd: float, ayanamsa: str) -> float:
    """Most recent new moon (elongation crossing 0) at or before jd."""
    e = _elongation(jd, ayanamsa)
    guess = jd - e / 12.19  # mean synodic motion ~12.19°/day
    # refine: find crossing in [guess-2, guess+2]
    lo = guess - 2.0
    while _elongation(lo, ayanamsa) < 300:  # ensure lo is before the crossing (elongation near 360)
        lo -= 0.5
    return _end_of_segment(_elongation, lo, 360.0, ayanamsa, max_days=6.0)


def _sankranti_before(jd: float, ayanamsa: str) -> float:
    s = _sun_lon(jd, ayanamsa)
    back = (s % 30.0) / 0.9856 + 1.5
    return _end_of_segment(_sun_lon, jd - back, 30.0, ayanamsa, max_days=5.0)


# ---------------------------------------------------------------- result types
@dataclass
class PanchangInput:
    on: date
    latitude: float
    longitude: float
    tz_name: str
    ayanamsa: str = "lahiri"


def _local(jd: float, tz: ZoneInfo) -> str:
    return jd_to_datetime(jd).astimezone(tz).isoformat(timespec="seconds")


def _tithi_info(elong: float) -> dict:
    idx = int(elong // 12.0)  # 0..29
    paksha = "shukla" if idx < 15 else "krishna"
    n = idx % 15
    name = "Purnima" if idx == 14 else "Amavasya" if idx == 29 else TITHI_NAMES[n]
    return {"index": idx + 1, "name": name, "paksha": paksha, "number_in_paksha": n + 1}


def _karana_name(elong: float) -> str:
    k = int(elong // 6.0)  # 0..59
    if k == 0:
        return "Kimstughna"
    if k >= 57:
        return ["Shakuni", "Chatushpada", "Naga"][k - 57]
    return MOVABLE_KARANAS[(k - 1) % 7]


def _segments(fn, jd_from: float, jd_to: float, span: float, ayanamsa: str, namer) -> list[dict]:
    """All values of a quantity between two instants, each with start/end JD."""
    out = []
    t = jd_from
    while t < jd_to:
        v = fn(t, ayanamsa)
        end = _end_of_segment(fn, t, span, ayanamsa)
        out.append({"value": namer(v), "start_jd": t, "end_jd": end})
        t = end + 1e-7
    return out


def compute_panchang(inp: PanchangInput) -> dict:
    tz = ZoneInfo(inp.tz_name)
    local_midnight = datetime.combine(inp.on, time(0, 0), tzinfo=tz)
    jd0 = julian_day_ut(local_midnight.astimezone(timezone.utc))
    sunrise, sunset = sun_rise_set(jd0, inp.latitude, inp.longitude)
    warnings: list[str] = []
    if sunrise is None or sunset is None:
        # Polar day/night: fall back to local 06:00 / 18:00 and say so.
        warnings.append("The Sun does not rise or set normally here on this date; 06:00 and 18:00 local time are used instead.")
        sunrise = jd0 + 0.25
        sunset = jd0 + 0.75
    next_sunrise = sun_rise_set(sunrise + 0.01, inp.latitude, inp.longitude)[0] or sunrise + 1.0
    a = inp.ayanamsa

    # --- five limbs at sunrise, each with its end time
    elong = _elongation(sunrise, a)
    sun_l, moon_l = _sun_moon(sunrise, a)
    tithis = _segments(_elongation, sunrise, next_sunrise, 12.0, a, lambda v: _tithi_info(v))
    naks = _segments(_moon_lon, sunrise, next_sunrise, NAKSHATRA_SPAN, a,
                     lambda v: {"index": int(v // NAKSHATRA_SPAN), "name": NAKSHATRAS[int(v // NAKSHATRA_SPAN)],
                                "pada": int((v % NAKSHATRA_SPAN) // (NAKSHATRA_SPAN / 4)) + 1})
    yogas = _segments(_yoga_angle, sunrise, next_sunrise, NAKSHATRA_SPAN, a,
                      lambda v: {"index": int(v // NAKSHATRA_SPAN) + 1, "name": YOGA_NAMES[int(v // NAKSHATRA_SPAN)]})
    karanas = _segments(_elongation, sunrise, next_sunrise, 6.0, a, lambda v: {"name": _karana_name(v)})
    for lst in (tithis, naks, yogas, karanas):
        for s in lst:
            s["start"] = _local(s.pop("start_jd"), tz)
            s["end"] = _local(s.pop("end_jd"), tz)
    for y in yogas:
        y["value"]["auspicious"] = y["value"]["name"] not in INAUSPICIOUS_YOGAS
    for k in karanas:
        k["value"]["vishti"] = k["value"]["name"] == "Vishti"

    wd = inp.on.weekday()
    vara = {"name": VARA_NAMES[wd], "english": inp.on.strftime("%A"), "lord": VARA_LORDS[wd]}

    # --- day periods
    day_len = sunset - sunrise
    night_len = next_sunrise - sunset
    def part(n: int) -> dict:
        s = sunrise + (n - 1) * day_len / 8
        return {"start": _local(s, tz), "end": _local(s + day_len / 8, tz)}
    midday = sunrise + day_len / 2
    muhurta = day_len / 15
    abhijit = {"start": _local(midday - muhurta / 2, tz), "end": _local(midday + muhurta / 2, tz),
               "note": "Many traditions do not use Abhijit Muhurta on Wednesdays." if wd == 2 else ""}
    brahma = {"start": _local(sunrise - 2 * night_len / 15, tz), "end": _local(sunrise - night_len / 15, tz)}
    dur = [{"start": _local(sunrise + (m - 1) * muhurta, tz), "end": _local(sunrise + m * muhurta, tz)} for m in DUR_MUHURTA[wd]]

    # --- moon rise / set
    moonrise = moonset = None
    with _lock:
        flg = swe.FLG_SWIEPH if ephemeris_source() == "swiss_ephemeris_files" else swe.FLG_MOSEPH
        geo = (inp.longitude, inp.latitude, 0.0)
        try:
            r = swe.rise_trans(jd0, swe.MOON, swe.CALC_RISE, geo, 0, 0, flg)
            if r[0] == 0 and r[1][0] < jd0 + 1:
                moonrise = _local(r[1][0], tz)
            r = swe.rise_trans(jd0, swe.MOON, swe.CALC_SET, geo, 0, 0, flg)
            if r[0] == 0 and r[1][0] < jd0 + 1:
                moonset = _local(r[1][0], tz)
        except swe.Error:
            pass

    # --- lunar month (amanta) and adhika check
    nm_prev = _new_moon_before(sunrise, a)
    nm_next = _end_of_segment(_elongation, sunrise, 360.0, a, max_days=31.0) if elong > 1e-6 else sunrise
    s_prev = int(_sun_lon(nm_prev, a) // 30)
    s_next = int(_sun_lon(nm_next, a) // 30)
    amanta_idx = (s_prev + 1) % 12  # Sun in Meena at new moon -> Chaitra
    adhika = s_prev == s_next
    tithi_now = _tithi_info(elong)
    purnimanta_idx = (amanta_idx + 1) % 12 if tithi_now["paksha"] == "krishna" else amanta_idx

    # --- solar month (sidereal Sun sign) and day count (Tamil rule: sankranti before sunset counts that day)
    sun_sign = int(sun_l // 30)
    sk = _sankranti_before(sunrise + 1e-4 + day_len, a)  # sankranti on or before this day's sunset
    sk_dt = jd_to_datetime(sk).astimezone(tz)
    sk_date = sk_dt.date()
    sk_day_sunset = sun_rise_set(julian_day_ut(datetime.combine(sk_date, time(0, 0), tzinfo=tz).astimezone(timezone.utc)), inp.latitude, inp.longitude)[1]
    first_day = sk_date if (sk_day_sunset and sk <= sk_day_sunset) else sk_date + timedelta(days=1)
    solar_sign = int(_sun_lon(sk + 1e-3, a) // 30)
    solar_day = (inp.on - first_day).days + 1

    # --- year
    shaka = inp.on.year - 78 - (1 if (inp.on.month <= 4 and amanta_idx >= 9) else 0)
    samvatsara = SAMVATSARAS[(shaka + 11) % 60]
    vikram = shaka + 135

    return {
        "date": inp.on.isoformat(),
        "location": {"latitude": inp.latitude, "longitude": inp.longitude, "timezone": inp.tz_name},
        "sunrise": _local(sunrise, tz),
        "sunset": _local(sunset, tz),
        "next_sunrise": _local(next_sunrise, tz),
        "moonrise": moonrise,
        "moonset": moonset,
        "vara": vara,
        "tithi": tithis,
        "nakshatra": naks,
        "yoga": yogas,
        "karana": karanas,
        "sun": {"sign": sun_sign, "sign_name": SIGNS[sun_sign], "longitude": round(sun_l, 4)},
        "moon": {"sign": int(moon_l // 30), "sign_name": SIGNS[int(moon_l // 30)], "longitude": round(moon_l, 4)},
        "lunar_month": {
            "amanta": LUNAR_MONTHS[amanta_idx], "purnimanta": LUNAR_MONTHS[purnimanta_idx], "adhika": adhika,
            "paksha": tithi_now["paksha"],
        },
        "solar_month": {
            "sign": solar_sign, "sign_name": SIGNS[solar_sign], "tamil": TAMIL_MONTHS[solar_sign],
            "malayalam": MALAYALAM_MONTHS[solar_sign], "day": solar_day, "sankranti": sk_dt.isoformat(timespec="seconds"),
        },
        "ritu": RITUS[((solar_sign + 1) % 12) // 2],
        "ayana": "Uttarayana" if sun_sign >= 9 or sun_sign <= 2 else "Dakshinayana",
        "year": {"shaka": shaka, "vikram_samvat": vikram, "samvatsara": samvatsara},
        "periods": {
            "rahu_kalam": part(RAHU_PART[wd]),
            "yamagandam": part(YAMA_PART[wd]),
            "gulika_kalam": part(GULIKA_PART[wd]),
            "abhijit_muhurta": abhijit,
            "brahma_muhurta": brahma,
            "dur_muhurta": dur,
        },
        "day_length_hours": round(day_len * 24, 3),
        "settings": {"ayanamsa": a, "ephemeris": ephemeris_source(), "month_system": "amanta (purnimanta also given)",
                     "sunrise": "upper limb with refraction"},
        "warnings": warnings,
    }
