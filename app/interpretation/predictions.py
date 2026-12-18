"""Rule-based daily and monthly outlooks.

Daily outlook factors (all calculated, none invented):
* Chandrabala: the transiting Moon's house from the natal Moon.
* Tarabala: the day's nakshatra counted from the birth nakshatra (9 taras).
* Panchanga quality: Rikta tithis, Vishti karana, inauspicious yogas.
* The running Mahadasha/Antardasha lords.

Monthly outlook: slow-planet Gochara (Jupiter, Saturn, Rahu/Ketu), the Sun's
sign for the month, ingresses during the month, Sade Sati status, and the
days when the Moon transits favourable houses from the natal Moon.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from ..engine.constants import NAKSHATRA_SPAN, PLANET_NAMES, SIGNS
from ..engine.ephemeris import julian_day_ut, sidereal_positions
from ..engine.panchang import PanchangInput, compute_panchang
from ..engine.transits import GOCHARA, compute_transits, house_from
from .texts import DISCLAIMER, GOCHARA_TEXT, HOUSE_THEMES, RIKTA_TITHIS, TARA_GOOD, TARA_NAMES, TARA_TEXT


def _n(p: str) -> str:
    return PLANET_NAMES[p][0]


def tara(birth_nak: int, day_nak: int) -> str:
    return TARA_NAMES[((day_nak - birth_nak) % 27) % 9]


def daily_outlook(natal: dict, on: date, lat: float, lon: float, tz_name: str, ayanamsa: str = "lahiri", node: str = "mean") -> dict:
    pan = compute_panchang(PanchangInput(on, lat, lon, tz_name, ayanamsa))
    tz = ZoneInfo(tz_name)
    sunrise = datetime.fromisoformat(pan["sunrise"]).astimezone(timezone.utc)
    tr = compute_transits(natal, sunrise, ayanamsa, node, with_cycles=False, with_ingresses=False)
    birth_nak = natal["janma_nakshatra"]["index"]
    moon = tr["planets"]["moon"]

    factors = []
    score = 0
    # Chandrabala
    cb_good = moon["house_from_moon"] in GOCHARA["moon"]
    score += 1 if cb_good else -1
    factors.append({"key": "chandrabala", "label": "Moon's transit (Chandrabala)", "good": cb_good,
                    "text": f"The Moon is in {SIGNS[moon['sign']]}, house {moon['house_from_moon']} from your Moon sign. "
                            + GOCHARA_TEXT["moon"]["good" if cb_good else "bad"]})
    # Tarabala, for each nakshatra running between sunrise and next sunrise
    taras = []
    for seg in pan["nakshatra"]:
        t = tara(birth_nak, seg["value"]["index"])
        taras.append({"nakshatra": seg["value"]["name"], "until": seg["end"], "tara": t, "good": t in TARA_GOOD})
    t0 = taras[0]
    score += 1 if t0["good"] else -1
    factors.append({"key": "tarabala", "label": "Star of the day (Tarabala)", "good": t0["good"],
                    "text": f"Today's star at sunrise is {t0['nakshatra']}. " + TARA_TEXT[t0["tara"]], "segments": taras})
    # Panchanga quality
    tithi = pan["tithi"][0]["value"]
    notes = []
    if tithi["number_in_paksha"] in RIKTA_TITHIS:
        notes.append(f"{tithi['name']} is a Rikta tithi, traditionally avoided for new beginnings.")
    if any(k["value"]["vishti"] for k in pan["karana"]):
        notes.append("Vishti (Bhadra) karana falls today; tradition avoids starting auspicious work during it.")
    if not pan["yoga"][0]["value"]["auspicious"]:
        notes.append(f"{pan['yoga'][0]['value']['name']} yoga at sunrise is traditionally considered unfavourable for new work.")
    if notes:
        score -= 1
    factors.append({"key": "panchanga", "label": "Quality of the day", "good": not notes,
                    "text": " ".join(notes) if notes else "No Rikta tithi, Vishti karana or inauspicious yoga at sunrise."})
    # Running dasha
    cur = natal["dasha"]["current"]
    if cur:
        factors.append({"key": "dasha", "label": "Running period", "good": None,
                        "text": "Mahadasha of " + _n(cur[0]["lord"]) + (f", Antardasha of {_n(cur[1]['lord'])}" if len(cur) > 1 else "")
                                + ". Daily factors play out within this longer background."})
    level = "favourable" if score >= 2 else "mixed" if score >= 0 else "careful"
    headline = {
        "favourable": "Traditionally a supportive day. Good for steady progress on what matters to you.",
        "mixed": "A mixed day by traditional measures. Routine work is fine; weigh bigger decisions.",
        "careful": "Traditionally a day for patience. Keep plans simple and avoid rushing important decisions.",
    }[level]
    return {
        "date": on.isoformat(), "level": level, "headline": headline, "factors": factors,
        "avoid_periods": {k: pan["periods"][k] for k in ("rahu_kalam", "yamagandam", "gulika_kalam")},
        "good_periods": {"abhijit_muhurta": pan["periods"]["abhijit_muhurta"]},
        "panchang": {"tithi": pan["tithi"][0], "nakshatra": pan["nakshatra"][0], "yoga": pan["yoga"][0], "vara": pan["vara"],
                     "sunrise": pan["sunrise"], "sunset": pan["sunset"]},
        "disclaimer": DISCLAIMER,
    }


def _moon_good_days(natal: dict, year: int, month: int, tz: ZoneInfo, ayanamsa: str, node: str) -> list[dict]:
    """For each day of the month at local 06:00: Moon sign, its house from natal Moon, and the tara."""
    moon_sign = natal["rashi"]["sign"]
    birth_nak = natal["janma_nakshatra"]["index"]
    d = date(year, month, 1)
    out = []
    while d.month == month:
        dt = datetime.combine(d, time(6, 0), tzinfo=tz).astimezone(timezone.utc)
        pos, _ = sidereal_positions(julian_day_ut(dt), ayanamsa, node)
        m = pos["moon"].longitude
        h = house_from(moon_sign, int(m // 30))
        t = tara(birth_nak, int(m // NAKSHATRA_SPAN))
        out.append({"date": d.isoformat(), "moon_house": h, "tara": t, "good": h in GOCHARA["moon"] and t in TARA_GOOD})
        d += timedelta(days=1)
    return out


def monthly_outlook(natal: dict, year: int, month: int, tz_name: str, ayanamsa: str = "lahiri", node: str = "mean") -> dict:
    tz = ZoneInfo(tz_name)
    mid = datetime(year, month, 15, 12, tzinfo=tz).astimezone(timezone.utc)
    tr = compute_transits(natal, mid, ayanamsa, node, with_cycles=True, with_ingresses=False)
    first = datetime(year, month, 1, tzinfo=tz).astimezone(timezone.utc)
    nxt = datetime(year + (month == 12), month % 12 + 1, 1, tzinfo=tz).astimezone(timezone.utc)
    from ..engine.transits import upcoming_ingresses
    ingresses = [i for i in upcoming_ingresses(first, ayanamsa, node, days=(nxt - first).days) if i["at"] < nxt.isoformat()]

    sections = []
    for p in ["jupiter", "saturn", "rahu", "ketu", "sun", "mars", "venus", "mercury"]:
        d = tr["planets"][p]
        good = d["result"] == "favourable"
        text = (f"{_n(p)} is in {SIGNS[d['sign']]}{' (retrograde)' if d['retrograde'] else ''}, house {d['house_from_moon']} from your Moon "
                f"({HOUSE_THEMES[d['house_from_moon']]}). " + GOCHARA_TEXT[p]["good" if d["favourable_from_moon"] else "bad"])
        if d["vedha_by"]:
            text += f" The good effect is traditionally obstructed (vedha) by {', '.join(_n(q) for q in d['vedha_by'])}."
        sections.append({"planet": p, "house_from_moon": d["house_from_moon"], "result": d["result"], "good": good, "text": text})

    weight = {"jupiter": 2, "saturn": 2, "rahu": 1, "ketu": 1, "sun": 1, "mars": 1, "venus": 0.5, "mercury": 0.5}
    score = sum(weight[s["planet"]] * (1 if s["good"] else -1) for s in sections)
    sat = tr["saturn"]
    notes = []
    if sat["sade_sati"]["active"]:
        notes.append("Sade Sati is running (Saturn within one sign of your Moon). Tradition advises patience, discipline and care with health and money.")
        score -= 1
    if sat["ashtama_shani"]["active"]:
        notes.append("Ashtama Shani is running (Saturn in the 8th from your Moon). Tradition advises caution with risks and health.")
        score -= 1
    if sat["kantaka_shani"]["active"]:
        notes.append("Kantaka Shani is running (Saturn in the 4th from your Moon). Tradition links it to home and peace-of-mind matters.")
    level = "favourable" if score >= 3 else "mixed" if score >= -2 else "careful"
    days = _moon_good_days(natal, year, month, tz, ayanamsa, node)
    cur = natal["dasha"]["current"]
    return {
        "year": year, "month": month, "level": level,
        "headline": {"favourable": "Traditionally a supportive month overall, led by the slow-moving planets.",
                     "mixed": "A mixed month by traditional measures. Use the favourable days below for important steps.",
                     "careful": "Traditionally a month for patience and steady effort. Plan important steps on the favourable days."}[level],
        "sections": sections, "notes": notes, "ingresses": ingresses,
        "favourable_days": [d["date"] for d in days if d["good"]], "days": days,
        "dasha": [{"lord": c["lord"], "level": c["level"], "end": c["end"]} for c in cur[:2]],
        "disclaimer": DISCLAIMER,
    }
