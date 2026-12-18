"""Marriage-related dosha checks computed from a calculated chart.

Every finding carries its basis (which house, which reference point) and the
traditional cancellation (parihara) conditions found, so nothing is a bare
verdict. Traditions differ; differences are stated, not hidden.
"""

from __future__ import annotations

from datetime import datetime, timedelta

# Houses counted for Mangal / Kuja / Chevvai dosha.
MANGAL_HOUSES = {
    "north_indian": {1, 4, 7, 8, 12},
    "south_indian": {2, 4, 7, 8, 12},
}
# Mars in these signs in these houses is a commonly cited exception.
MARS_HOUSE_SIGN_EXCEPTIONS = {
    1: {0, 7},          # own signs Aries / Scorpio in the 1st
    2: {2, 5},          # Gemini / Virgo in the 2nd
    4: {0, 7},          # Aries / Scorpio in the 4th
    7: {3, 9},          # Cancer / Capricorn in the 7th
    8: {8, 11},         # Sagittarius / Pisces in the 8th
    12: {1, 6},         # Taurus / Libra in the 12th
}
MALEFICS_PAPASAMYAM = {"mars": 1.0, "saturn": 1.0, "rahu": 1.0, "ketu": 1.0, "sun": 0.5}
PAPA_HOUSES = {1, 2, 4, 7, 8, 12}


def _house_from(ref_sign: int, sign: int) -> int:
    return ((sign - ref_sign) % 12) + 1


def mangal_dosha(chart: dict, tradition: str) -> dict:
    style = "north_indian" if tradition == "north_indian" else "south_indian"
    houses = MANGAL_HOUSES[style]
    mars = chart["planets"]["mars"]
    refs = {"lagna": chart["lagna"]["sign"], "moon": chart["planets"]["moon"]["sign"], "venus": chart["planets"]["venus"]["sign"]}
    if not chart["lagna"]["reliable"]:
        refs.pop("lagna")
    found = []
    for name, s in refs.items():
        h = _house_from(s, mars["sign"])
        if h in houses:
            found.append({"from": name, "house": h})

    cancellations = []
    if found:
        if mars["dignity"] in ("own", "exalted", "moolatrikona"):
            cancellations.append("Mars is in its own or exaltation sign.")
        for f in found:
            if mars["sign"] in MARS_HOUSE_SIGN_EXCEPTIONS.get(f["house"], set()):
                cancellations.append(f"Mars in {mars['sign_name']} in house {f['house']} (from {f['from']}) is a classical exception.")
        if mars["sign"] == chart["planets"]["jupiter"]["sign"]:
            cancellations.append("Mars is conjunct Jupiter.")
        if mars["sign"] == chart["planets"]["moon"]["sign"]:
            cancellations.append("Mars is conjunct the Moon (Chandra-Mangala).")
        if any(a["from"] == "jupiter" and a["target_sign"] == mars["sign"] for a in chart["aspects"]):
            cancellations.append("Jupiter aspects Mars.")
    return {
        "present": bool(found),
        "placements": found,
        "houses_used": sorted(houses),
        "style": style,
        "cancellations": cancellations,
        "cancelled": bool(found) and bool(cancellations),
        "note": ("North Indian practice counts houses 1, 4, 7, 8, 12; South Indian practice counts 2, 4, 7, 8, 12. "
                 "Both are checked from Lagna, Moon and Venus." + ("" if chart["lagna"]["reliable"] else " Lagna was skipped because the birth time is unknown.")),
    }


def papasamyam(chart: dict) -> dict:
    """Kerala-style malefic count from Lagna, Moon and Venus."""
    refs = {"lagna": chart["lagna"]["sign"], "moon": chart["planets"]["moon"]["sign"], "venus": chart["planets"]["venus"]["sign"]}
    if not chart["lagna"]["reliable"]:
        refs.pop("lagna")
    items, total = [], 0.0
    for ref, s in refs.items():
        for p, w in MALEFICS_PAPASAMYAM.items():
            h = _house_from(s, chart["planets"][p]["sign"])
            if h in PAPA_HOUSES:
                items.append({"planet": p, "from": ref, "house": h, "points": w})
                total += w
    return {"points": total, "items": items}


def dasha_changes(chart: dict, start: datetime, years: int = 30) -> list[datetime]:
    end = start + timedelta(days=365.25 * years)
    out = []
    for p in chart["dasha"]["periods"]:
        t = datetime.fromisoformat(p["start"])
        if start <= t <= end:
            out.append(t)
    return out


def dasa_sandhi(bride: dict, groom: dict, now: datetime, window_days: int = 183) -> dict:
    """Both partners starting a new Mahadasha within ~6 months of each other."""
    bc, gc = dasha_changes(bride, now), dasha_changes(groom, now)
    overlaps = []
    for b in bc:
        for g in gc:
            if abs((b - g).days) <= window_days:
                overlaps.append({"bride_change": b.date().isoformat(), "groom_change": g.date().isoformat()})
    return {"present": bool(overlaps), "overlaps": overlaps, "window_days": window_days,
            "reliable": bride["dasha"]["reliable"] and groom["dasha"]["reliable"]}


def seventh_house(chart: dict) -> dict:
    h7 = chart["houses"][6]
    lord = h7["lord"]
    d9 = chart["vargas"]["D9"]
    d9_7th_sign = (d9["lagna_sign"] + 6) % 12
    return {
        "sign": h7["sign"],
        "lord": lord,
        "lord_house": h7["lord_house"],
        "lord_dignity": chart["planets"][lord]["dignity"],
        "occupants": h7["occupants"],
        "aspected_by": [a["from"] for a in chart["aspects"] if a["target_sign"] == h7["sign"]],
        "venus": {k: chart["planets"]["venus"][k] for k in ("sign", "house", "dignity", "retrograde", "combust")},
        "jupiter": {k: chart["planets"]["jupiter"][k] for k in ("sign", "house", "dignity", "retrograde", "combust")},
        "navamsa": {
            "lagna_sign": d9["lagna_sign"],
            "seventh_sign": d9_7th_sign,
            "venus_sign": d9["placements"]["venus"],
            "jupiter_sign": d9["placements"]["jupiter"],
            "occupants_7th": [p for p, s in d9["placements"].items() if s == d9_7th_sign],
        },
        "reliable": chart["lagna"]["reliable"],
    }
