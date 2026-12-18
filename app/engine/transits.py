"""Planetary transits (Gochara) relative to a birth chart.

* Current sidereal positions of the nine grahas.
* House counted from the natal Moon (the traditional Gochara reference) and
  from the natal Lagna (when the birth time is known).
* Classical favourable houses from the Moon (Phaladeepika / Muhurta texts).
  Vedha (obstruction) points are reported where they apply.
* Sade Sati (Saturn in the 12th, 1st and 2nd from the Moon), Ashtama Shani
  (8th) and Kantaka/Ardhashtama Shani (4th), with real start and end dates found by
  searching Saturn's ephemeris, including retrograde re-entries.
* Upcoming sign changes (ingresses) of each planet.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .constants import NAKSHATRAS, NAKSHATRA_SPAN, SIGNS
from .dignity import dignity
from .ephemeris import jd_to_datetime, julian_day_ut, sidereal_longitude, sidereal_positions

# Favourable houses from the natal Moon, and the vedha house that cancels each one.
GOCHARA = {
    "sun": {3: 9, 6: 12, 10: 4, 11: 5},
    "moon": {1: 5, 3: 9, 6: 12, 7: 2, 10: 4, 11: 8},
    "mars": {3: 12, 6: 9, 11: 5},
    "mercury": {2: 5, 4: 3, 6: 9, 8: 1, 10: 8, 11: 12},
    "jupiter": {2: 12, 5: 4, 7: 3, 9: 10, 11: 8},
    "venus": {1: 8, 2: 7, 3: 1, 4: 10, 5: 9, 8: 5, 9: 11, 11: 6, 12: 3},
    "saturn": {3: 12, 6: 9, 11: 5},
    "rahu": {3: 12, 6: 9, 11: 5},
    "ketu": {3: 12, 6: 9, 11: 5},
}
# Sun/Saturn and Moon/Mercury do not obstruct each other (father-son pairs).
VEDHA_EXEMPT = {frozenset(("sun", "saturn")), frozenset(("moon", "mercury"))}

SLOW = ["jupiter", "saturn", "rahu", "ketu"]


def house_from(ref_sign: int, sign: int) -> int:
    return (sign - ref_sign) % 12 + 1


def _sign_at(jd: float, planet: str, ayanamsa: str, node: str) -> int:
    return int(sidereal_longitude(jd, planet, ayanamsa, node) // 30)


def _next_ingress(jd: float, planet: str, ayanamsa: str, node: str, max_days: float) -> tuple[float, int] | None:
    """Next time the planet changes sign (either direction), within max_days."""
    start = _sign_at(jd, planet, ayanamsa, node)
    step = {"moon": 0.1, "sun": 1.0, "mercury": 0.5, "venus": 1.0, "mars": 1.0}.get(planet, 3.0)
    t = jd
    while t - jd < max_days:
        nt = t + step
        s = _sign_at(nt, planet, ayanamsa, node)
        if s != start:
            lo, hi = t, nt
            for _ in range(36):
                mid = (lo + hi) / 2
                if _sign_at(mid, planet, ayanamsa, node) != start:
                    hi = mid
                else:
                    lo = mid
            return hi, _sign_at(hi + 1e-6, planet, ayanamsa, node)
        t = nt
    return None


def upcoming_ingresses(at: datetime, ayanamsa: str, node: str, days: int = 365) -> list[dict]:
    jd = julian_day_ut(at)
    out = []
    for p in ["sun", "mars", "mercury", "venus", "jupiter", "saturn", "rahu", "ketu"]:
        t = jd
        for _ in range(12):
            r = _next_ingress(t, p, ayanamsa, node, jd + days - t)
            if not r:
                break
            when, sign = r
            out.append({"planet": p, "sign": sign, "sign_name": SIGNS[sign], "at": jd_to_datetime(when).isoformat(timespec="minutes")})
            t = when + 0.5
            if p in ("sun", "mars", "venus", "mercury") and len([o for o in out if o["planet"] == p]) >= 3:
                break
    out.sort(key=lambda x: x["at"])
    return out


def _saturn_windows(moon_sign: int, at: datetime, ayanamsa: str, node: str, years_back: int = 8, years_fwd: int = 32) -> list[dict]:
    """Periods Saturn spends in each sign, from a few years back to ~30 years ahead."""
    start = at - timedelta(days=365.25 * years_back)
    jd = julian_day_ut(start)
    end_jd = julian_day_ut(at + timedelta(days=365.25 * years_fwd))
    sign = _sign_at(jd, "saturn", ayanamsa, node)
    seg_start = jd
    spans = []
    t = jd
    while t < end_jd:
        r = _next_ingress(t, "saturn", ayanamsa, node, end_jd - t)
        if not r:
            spans.append((seg_start, end_jd, sign, True))
            break
        when, new_sign = r
        spans.append((seg_start, when, sign, False))
        seg_start, sign, t = when, new_sign, when + 0.5
    else:
        spans.append((seg_start, end_jd, sign, True))
    return [{"from": a, "to": b, "house": house_from(moon_sign, s), "open_end": oe} for a, b, s, oe in spans]


def saturn_cycles(moon_sign: int, at: datetime, ayanamsa: str, node: str) -> dict:
    spans = _saturn_windows(moon_sign, at, ayanamsa, node)
    now_jd = julian_day_ut(at)

    def group(houses: set[int]) -> list[dict]:
        """Merge consecutive spans whose house is in `houses` (handles retrograde back-and-forth)."""
        out: list[dict] = []
        cur = None
        for s in spans:
            if s["house"] in houses:
                if cur is None:
                    cur = {"from": s["from"], "to": s["to"], "phases": []}
                cur["to"] = s["to"]
                cur["phases"].append(s)
            elif cur is not None:
                out.append(cur)
                cur = None
        if cur is not None:
            out.append(cur)
        # A retrograde dip out of the window and back within ~a year is the same cycle.
        merged: list[dict] = []
        for g in out:
            if merged and g["from"] - merged[-1]["to"] < 400:
                merged[-1]["to"] = g["to"]
                merged[-1]["phases"].extend(g["phases"])
            else:
                merged.append(g)
        return merged

    def fmt(g: dict, phase_names: dict[int, str] | None = None) -> dict:
        d = {"start": jd_to_datetime(g["from"]).date().isoformat(), "end": jd_to_datetime(g["to"]).date().isoformat(),
             "active": g["from"] <= now_jd < g["to"]}
        if phase_names:
            phases = []
            for ph in g["phases"]:
                if phases and phases[-1]["house"] == ph["house"]:
                    phases[-1]["end"] = jd_to_datetime(ph["to"]).date().isoformat()
                    continue
                phases.append({"house": ph["house"], "name": phase_names[ph["house"]],
                               "start": jd_to_datetime(ph["from"]).date().isoformat(), "end": jd_to_datetime(ph["to"]).date().isoformat()})
            d["phases"] = phases
        return d

    names = {12: "Rising phase (12th from Moon)", 1: "Peak phase (over the Moon)", 2: "Setting phase (2nd from Moon)"}
    sade = [fmt(g, names) for g in group({12, 1, 2}) if g["to"] > now_jd - 1]
    ashtama = [fmt(g) for g in group({8}) if g["to"] > now_jd - 1]
    kantaka = [fmt(g) for g in group({4}) if g["to"] > now_jd - 1]
    current_house = next(s["house"] for s in spans if s["from"] <= now_jd < s["to"])
    return {
        "saturn_house_from_moon": current_house,
        "sade_sati": {"active": current_house in (12, 1, 2), "periods": sade[:2]},
        "ashtama_shani": {"active": current_house == 8, "periods": ashtama[:1]},
        "kantaka_shani": {"active": current_house == 4, "periods": kantaka[:1],
                          "note": "Saturn in the 4th from the Moon (Ardhashtama Shani). Some traditions also count the 7th and 10th."},
    }


def compute_transits(natal: dict, at: datetime, ayanamsa: str = "lahiri", node: str = "mean", with_cycles: bool = True,
                     with_ingresses: bool = True) -> dict:
    """natal = output of compute_chart()."""
    at = at.astimezone(timezone.utc)
    jd = julian_day_ut(at)
    pos, _ = sidereal_positions(jd, ayanamsa, node)
    moon_sign = natal["rashi"]["sign"]
    lagna_sign = natal["lagna"]["sign"] if natal["lagna"]["reliable"] else None

    planets = {}
    for p, b in pos.items():
        sign = int(b.longitude // 30)
        nak = int(b.longitude // NAKSHATRA_SPAN)
        h_moon = house_from(moon_sign, sign)
        fav = h_moon in GOCHARA[p]
        planets[p] = {
            "longitude": round(b.longitude, 4), "sign": sign, "sign_name": SIGNS[sign],
            "deg_in_sign": round(b.longitude % 30, 4), "nakshatra": NAKSHATRAS[nak], "nakshatra_index": nak,
            "retrograde": b.speed < 0 and p not in ("rahu", "ketu"),
            "dignity": dignity(p, sign, b.longitude % 30) if p not in ("rahu", "ketu") else None,
            "house_from_moon": h_moon,
            "house_from_lagna": house_from(lagna_sign, sign) if lagna_sign is not None else None,
            "natal_sign": natal["planets"][p]["sign"],
            "favourable_from_moon": fav,
            "vedha_by": [],
        }
    # Vedha: a favourable transit is obstructed when another planet occupies its vedha house.
    for p, d in planets.items():
        if not d["favourable_from_moon"]:
            continue
        vh = GOCHARA[p][d["house_from_moon"]]
        for q, e in planets.items():
            if q != p and e["house_from_moon"] == vh and frozenset((p, q)) not in VEDHA_EXEMPT:
                d["vedha_by"].append(q)
    for d in planets.values():
        d["result"] = ("favourable" if not d["vedha_by"] else "obstructed") if d["favourable_from_moon"] else "unfavourable"

    out = {
        "at": at.isoformat(timespec="minutes"),
        "natal_moon_sign": moon_sign, "natal_lagna_sign": lagna_sign,
        "planets": planets,
        "settings": {"ayanamsa": ayanamsa, "node": node, "reference": "houses counted from the natal Moon sign (Chandra lagna)"},
    }
    if with_cycles:
        out["saturn"] = saturn_cycles(moon_sign, at, ayanamsa, node)
        jh = planets["jupiter"]["house_from_moon"]
        out["jupiter"] = {"house_from_moon": jh, "favourable": jh in GOCHARA["jupiter"]}
    if with_ingresses:
        out["upcoming"] = upcoming_ingresses(at, ayanamsa, node)
    return out
