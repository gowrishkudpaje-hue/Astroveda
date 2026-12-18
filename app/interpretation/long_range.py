"""Rule-based long-range outlooks: one year, five years, ten years.

Built from three calculated layers only:
1. Vimshottari periods (Mahadasha / Antardasha) that fall in the window, each
   rated from the period lord's placement in the person's chart.
2. Slow-planet transits (Jupiter, Saturn, Rahu/Ketu): the exact dates each one
   spends in each sign, and that sign's house from the natal Moon.
3. Saturn cycles (Sade Sati, Ashtama, Kantaka Shani) with real dates.

Each sub-period (month for one year, year for 5/10 years) gets a level from
these factors at its midpoint, and every rating lists the factors behind it.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from ..engine.constants import PLANET_NAMES, SIGNS
from ..engine.ephemeris import jd_to_datetime, julian_day_ut, sidereal_longitude
from ..engine.transits import GOCHARA, _next_ingress, house_from, saturn_cycles
from .dasha_meanings import antardasha_reading, lord_profile
from .life_areas import area_outlook, area_overview
from .texts import DISCLAIMER, HOUSE_THEMES

SLOW = ["jupiter", "saturn", "rahu"]
TRANSIT_TEXT = {
    "jupiter": ("Jupiter's support traditionally brings growth, good counsel and family happiness in {theme}.",
                "Jupiter here is traditionally a time to be patient with plans around {theme}."),
    "saturn": ("Saturn here traditionally rewards steady work, especially in {theme}.",
               "Saturn here traditionally asks for patience and discipline around {theme}."),
    "rahu": ("Rahu here traditionally opens unexpected opportunities in {theme}.",
             "Rahu here traditionally calls for caution with shortcuts around {theme}."),
}
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


def _n(p: str) -> str:
    return PLANET_NAMES[p][0]


def _dt(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, 12, tzinfo=timezone.utc)


def sign_spans(planet: str, start: date, end: date, ayanamsa: str, node: str) -> list[dict]:
    jd = julian_day_ut(_dt(start))
    end_jd = julian_day_ut(_dt(end))
    sign = int(sidereal_longitude(jd, planet, ayanamsa, node) // 30)
    spans, seg, t = [], jd, jd
    while t < end_jd:
        r = _next_ingress(t, planet, ayanamsa, node, end_jd - t)
        if not r:
            break
        when, new = r
        spans.append((seg, when, sign))
        seg, sign, t = when, new, when + 0.5
    spans.append((seg, end_jd, sign))
    return [{"from": jd_to_datetime(a).date().isoformat(), "to": jd_to_datetime(b).date().isoformat(), "sign": s} for a, b, s in spans]


def _dasha_in_window(chart: dict, start: date, end: date) -> list[dict]:
    out = []
    s_iso, e_iso = start.isoformat(), end.isoformat()
    for md in chart["dasha"]["periods"]:
        if md["end"][:10] < s_iso or md["start"][:10] > e_iso:
            continue
        for ad in md.get("children", []):
            if ad["end"][:10] < s_iso or ad["start"][:10] > e_iso:
                continue
            r = antardasha_reading(chart, md["lord"], ad)
            out.append({"mahadasha": md["lord"], "antardasha": ad["lord"], "start": ad["start"][:10], "end": ad["end"][:10],
                        "level": r["level"], "summary": r["summary"]})
    return out


def _at(spans: list[dict], iso: str) -> dict | None:
    return next((s for s in spans if s["from"] <= iso < s["to"]), spans[-1] if spans else None)


def _rate(iso: str, moon_sign: int, spans: dict[str, list[dict]], periods: list[dict], md_levels: dict[str, str], saturn: dict) -> dict:
    score, factors = 0.0, []
    for p in SLOW:
        s = _at(spans[p], iso)
        if not s:
            continue
        h = house_from(moon_sign, s["sign"])
        good = h in GOCHARA[p]
        w = 2 if p != "rahu" else 1
        score += w if good else -w / 2  # most houses are 'unfavourable' in Gochara; tradition reads them as milder
        factors.append({"planet": p, "house": h, "good": good, "text": f"{_n(p)} in {SIGNS[s['sign']]} ({h} from Moon)"})
    ad = next((x for x in periods if x["start"] <= iso < x["end"]), None)
    if ad:
        lv = {"supportive": 1.5, "mixed": 0, "challenging": -1.5}[ad["level"]]
        mdl = {"supportive": 1, "mixed": 0, "challenging": -1}[md_levels.get(ad["mahadasha"], "mixed")]
        score += lv + mdl
        factors.append({"planet": ad["antardasha"], "good": lv > 0 if lv else None,
                        "text": f"{_n(ad['mahadasha'])}–{_n(ad['antardasha'])} period ({ad['level']})"})
    for key, label in (("sade_sati", "Sade Sati"), ("ashtama_shani", "Ashtama Shani")):
        for per in saturn[key]["periods"]:
            if per["start"] <= iso < per["end"]:
                score -= 1.5
                factors.append({"planet": "saturn", "good": False, "text": f"{label} running"})
    level = "favourable" if score >= 2.5 else "mixed" if score > -3 else "careful"
    return {"level": level, "score": round(score, 1), "factors": factors}


def long_range_outlook(chart: dict, start: date, years: int, ayanamsa: str = "lahiri", node: str = "mean") -> dict:
    end = date(start.year + years, start.month, min(start.day, 28))
    moon = chart["rashi"]["sign"]
    spans = {p: sign_spans(p, start, end, ayanamsa, node) for p in SLOW}
    spans["ketu"] = [{**s, "sign": (s["sign"] + 6) % 12} for s in spans["rahu"]]
    periods = _dasha_in_window(chart, start, end)
    md_levels = {md["lord"]: lord_profile(chart, md["lord"])["level"] for md in chart["dasha"]["periods"]}
    saturn = saturn_cycles(moon, _dt(start), ayanamsa, node)

    # Sub-periods: months for a one-year view, years otherwise.
    steps = []
    if years == 1:
        for i in range(12):
            y, m = start.year + (start.month - 1 + i) // 12, (start.month - 1 + i) % 12 + 1
            steps.append((f"{MONTHS[m - 1]} {y}", date(y, m, 15)))
    else:
        for i in range(years):
            a = date(start.year + i, start.month, min(start.day, 28))
            b = date(start.year + i + 1, start.month, min(start.day, 28))
            steps.append((f"{a.strftime('%b %Y')} – {b.strftime('%b %Y')}", a + (b - a) / 2))
    timeline = [{"label": lab, "mid": mid.isoformat(), **_rate(mid.isoformat(), moon, spans, periods, md_levels, saturn)} for lab, mid in steps]
    profiles = {p: lord_profile(chart, p) for p in PLANET_NAMES}
    for t in timeline:
        iso = t["mid"]
        signs = {p: _at(spans[p], iso)["sign"] for p in ("jupiter", "saturn", "rahu", "ketu")}
        ad = next((x for x in periods if x["start"] <= iso < x["end"]), None)
        cycle = any(per["start"] <= iso < per["end"] for k in ("sade_sati", "ashtama_shani") for per in saturn[k]["periods"])
        t["areas"] = area_outlook(chart, iso, signs, ad["mahadasha"] if ad else None, ad["antardasha"] if ad else None,
                                  profiles, cycle)
    areas = area_overview(timeline, "months" if years == 1 else "years")

    transits = []
    for p in ["jupiter", "saturn", "rahu", "ketu"]:
        for s in spans[p]:
            h = house_from(moon, s["sign"])
            good = h in GOCHARA[p]
            tmpl = TRANSIT_TEXT.get(p if p != "ketu" else "rahu")
            text = (tmpl[0] if good else tmpl[1]).format(theme=HOUSE_THEMES[h]) if p != "ketu" else (
                "Ketu here traditionally supports detachment and inner work." if good else "Ketu here traditionally asks you to stay grounded.")
            transits.append({"planet": p, "sign": s["sign"], "sign_name": SIGNS[s["sign"]], "from": s["from"], "to": s["to"],
                             "house_from_moon": h, "good": good, "text": text})

    good_runs = [t["label"] for t in timeline if t["level"] == "favourable"]
    hard_runs = [t["label"] for t in timeline if t["level"] == "careful"]
    unit = "months" if years == 1 else "years"
    summary = []
    if good_runs:
        summary.append(f"Traditionally the most supportive {unit}: " + ", ".join(good_runs[:6]) + ".")
    if hard_runs:
        summary.append(f"{unit.capitalize()} that call for more patience: " + ", ".join(hard_runs[:6]) + ".")
    if not good_runs and not hard_runs:
        summary.append(f"No {unit} stand out strongly either way; results depend on steady effort.")
    md_changes = [md["start"][:10] for md in chart["dasha"]["periods"] if start.isoformat() < md["start"][:10] < end.isoformat()]
    if md_changes:
        when = date.fromisoformat(md_changes[0]).strftime("%B %Y")
        summary.append(f"A major life phase (Mahadasha) changes around {when}, traditionally a turning point.")
    ss = [p for p in saturn["sade_sati"]["periods"] if p["start"] < end.isoformat() and p["end"] > start.isoformat()]
    if ss:
        a, b = (date.fromisoformat(ss[0][k]).strftime("%b %Y") for k in ("start", "end"))
        summary.append(f"Sade Sati, a long demanding Saturn phase, overlaps this window ({a} to {b}).")

    return {
        "years": years, "start": start.isoformat(), "end": end.isoformat(),
        "summary": summary, "areas": areas, "timeline": timeline, "periods": periods, "transits": transits,
        "saturn": {k: saturn[k] for k in ("sade_sati", "ashtama_shani", "kantaka_shani")},
        "reliable": chart["dasha"]["reliable"],
        "method": ("Each life area is tied to fixed houses of your chart. Its level combines the slow-moving planets' transits "
                   "over those houses (from your Moon, and from your Lagna when the birth time is known), whether the "
                   "running dasha periods are linked to that area, and Saturn cycles."),
        "disclaimer": DISCLAIMER,
    }
