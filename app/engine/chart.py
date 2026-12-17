"""Birth chart assembly: combines ephemeris output with the Parashari rules.

This module performs no interpretation. It only produces the structured,
calculated facts that interpretation modules and the UI consume.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from . import ephemeris
from .constants import (
    COMBUSTION_ORB,
    COMBUSTION_ORB_RETRO,
    DIVISION_NAMES,
    DIVISIONS,
    NAKSHATRA_LORDS,
    NAKSHATRA_SPAN,
    NAKSHATRAS,
    NODE_ASPECTS_OPTIONAL,
    PADA_SPAN,
    PLANET_NAMES,
    PLANETS,
    SIGN_LORDS,
    SIGNS,
    SIGNS_SANSKRIT,
    SPECIAL_ASPECTS,
)
from .dasha import current_periods, vimshottari
from .dignity import dignity
from .divisional import varga_sign
from .timeconv import resolve_birth_time


@dataclass
class BirthInput:
    birth_date: date
    birth_time: time | None  # None = unknown
    latitude: float
    longitude: float
    tz_name: str | None
    time_basis: str = "zone"
    fixed_offset_hours: float | None = None
    time_uncertainty_minutes: int = 0
    ayanamsa: str = "lahiri"
    node: str = "mean"
    dasha_year_days: float = 365.25
    include_node_aspects: bool = False


def dms(deg: float) -> str:
    total_seconds = round(deg * 3600)
    d, rem = divmod(total_seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{d}°{m:02d}'{s:02d}\""


def nakshatra_info(lon: float) -> dict:
    lon %= 360.0
    idx = int(lon // NAKSHATRA_SPAN)
    within = lon - idx * NAKSHATRA_SPAN
    pada = int(within // PADA_SPAN) + 1
    return {
        "index": idx,
        "name": NAKSHATRAS[idx],
        "pada": min(pada, 4),
        "lord": NAKSHATRA_LORDS[idx],
        "degrees_into": within,
    }


def sign_info(lon: float) -> dict:
    lon %= 360.0
    s = int(lon // 30.0)
    d = lon - s * 30.0
    return {"sign": s, "sign_name": SIGNS[s], "sign_sanskrit": SIGNS_SANSKRIT[s], "deg_in_sign": d, "dms": dms(d)}


def _angular_distance(a: float, b: float) -> float:
    d = abs((a - b) % 360.0)
    return min(d, 360.0 - d)


def _aspects(planet_signs: dict[str, int], include_nodes: bool) -> list[dict]:
    out = []
    for p, s in planet_signs.items():
        houses = SPECIAL_ASPECTS.get(p, [7])
        kind = "graha_drishti"
        if p in ("rahu", "ketu"):
            if not include_nodes:
                continue
            houses = NODE_ASPECTS_OPTIONAL
            kind = "node_drishti_tradition_dependent"
        for h in houses:
            target = (s + h - 1) % 12
            out.append({
                "from": p,
                "nth": h,
                "target_sign": target,
                "target_planets": [q for q, qs in planet_signs.items() if qs == target and q != p],
                "kind": kind,
            })
    return out


def _conjunctions(planets: dict[str, dict]) -> list[dict]:
    by_sign: dict[int, list[str]] = {}
    for k, v in planets.items():
        by_sign.setdefault(v["sign"], []).append(k)
    out = []
    for s, ps in sorted(by_sign.items()):
        if len(ps) < 2:
            continue
        pairs = []
        for i, a in enumerate(ps):
            for b in ps[i + 1:]:
                if {a, b} == {"rahu", "ketu"}:
                    continue
                pairs.append({"a": a, "b": b, "orb": _angular_distance(planets[a]["longitude"], planets[b]["longitude"])})
        out.append({"sign": s, "planets": ps, "pairs": pairs})
    return out


def _vargas(lagna_lon: float, planet_lons: dict[str, float]) -> dict:
    result = {}
    for n in DIVISIONS:
        result[f"D{n}"] = {
            "division": n,
            "name": DIVISION_NAMES[n],
            "lagna_sign": varga_sign(lagna_lon, n),
            "placements": {k: varga_sign(v, n) for k, v in planet_lons.items()},
        }
    return result


def compute_chart(inp: BirthInput, *, now: datetime | None = None) -> dict:
    warnings: list[str] = []
    time_known = inp.birth_time is not None
    t = inp.birth_time or time(12, 0)
    if not time_known:
        warnings.append(
            "Birth time is unknown. Noon was used. Lagna, houses, divisional charts and "
            "dasha dates are NOT reliable; Moon sign/nakshatra are checked across the whole day."
        )

    resolved = resolve_birth_time(
        inp.birth_date, t, tz_name=inp.tz_name, longitude=inp.longitude,
        time_basis=inp.time_basis, fixed_offset_hours=inp.fixed_offset_hours,
    )
    warnings.extend(resolved.warnings)
    jd = ephemeris.julian_day_ut(resolved.utc)

    bodies, ayan = ephemeris.sidereal_positions(jd, inp.ayanamsa, inp.node)
    asc = ephemeris.sidereal_ascendant(jd, inp.latitude, inp.longitude, inp.ayanamsa)
    if abs(inp.latitude) > 60:
        warnings.append("High latitude: ascendant calculations become unstable beyond ~60°.")

    lagna_lon = asc["ascendant"]
    lagna_sign = int(lagna_lon // 30)
    sun_lon = bodies["sun"].longitude

    planets: dict[str, dict] = {}
    for key in PLANETS:
        b = bodies[key]
        si = sign_info(b.longitude)
        retro = b.speed < 0 if key not in ("rahu", "ketu") else True
        combust = False
        if key in COMBUSTION_ORB:
            orb = COMBUSTION_ORB_RETRO.get(key, COMBUSTION_ORB[key]) if retro else COMBUSTION_ORB[key]
            combust = _angular_distance(b.longitude, sun_lon) <= orb
        planets[key] = {
            "key": key,
            "name": PLANET_NAMES[key][0],
            "sanskrit": PLANET_NAMES[key][1],
            "longitude": b.longitude,
            "latitude": b.latitude,
            "speed": b.speed,
            "retrograde": retro,
            **si,
            "nakshatra": nakshatra_info(b.longitude),
            "house": ((si["sign"] - lagna_sign) % 12) + 1,
            "sign_lord": SIGN_LORDS[si["sign"]],
            "dignity": dignity(key, si["sign"], si["deg_in_sign"]),
            "combust": combust,
        }

    houses = []
    for h in range(12):
        s = (lagna_sign + h) % 12
        houses.append({
            "house": h + 1,
            "sign": s,
            "sign_name": SIGNS[s],
            "lord": SIGN_LORDS[s],
            "lord_house": planets[SIGN_LORDS[s]]["house"],
            "occupants": [k for k, v in planets.items() if v["sign"] == s],
        })

    planet_lons = {k: v["longitude"] for k, v in planets.items()}
    vargas = _vargas(lagna_lon, planet_lons)

    dasha = vimshottari(planets["moon"]["longitude"], resolved.utc, year_days=inp.dasha_year_days, levels=3)
    now = now or datetime.now(resolved.utc.tzinfo)
    current = current_periods(dasha["periods"], now)

    # Uncertainty analysis
    uncertainty = {"birth_time_known": time_known, "minutes": inp.time_uncertainty_minutes, "stable": {}}
    if not time_known:
        uncertainty.update(_unknown_time_moon_range(inp))
    elif inp.time_uncertainty_minutes > 0:
        uncertainty["stable"] = _varga_stability(inp, resolved.utc, lagna_lon, planet_lons)
        unstable = [k for k, v in uncertainty["stable"].items() if not v]
        if unstable:
            warnings.append(
                f"With ±{inp.time_uncertainty_minutes} min uncertainty, the Lagna changes sign in: "
                + ", ".join(unstable) + "."
            )

    return {
        "settings": {
            "zodiac": "sidereal",
            "ayanamsa": inp.ayanamsa,
            "ayanamsa_value": ayan,
            "ayanamsa_dms": dms(ayan),
            "node": inp.node,
            "house_system": "whole_sign",
            "ephemeris": ephemeris.ephemeris_source(),
            "dasha_year_days": inp.dasha_year_days,
            "node_aspects_included": inp.include_node_aspects,
        },
        "time": {
            "utc": resolved.utc.isoformat(),
            "offset_hours": resolved.offset_hours,
            "basis": resolved.basis,
            "tz_name": resolved.tz_name,
            "julian_day_ut": jd,
        },
        "location": {"latitude": inp.latitude, "longitude": inp.longitude},
        "lagna": {
            "longitude": lagna_lon,
            **sign_info(lagna_lon),
            "nakshatra": nakshatra_info(lagna_lon),
            "lord": SIGN_LORDS[lagna_sign],
            "reliable": time_known,
        },
        "rashi": sign_info(planets["moon"]["longitude"]),
        "janma_nakshatra": nakshatra_info(planets["moon"]["longitude"]),
        "planets": planets,
        "houses": houses,
        "aspects": _aspects({k: v["sign"] for k, v in planets.items()}, inp.include_node_aspects),
        "conjunctions": _conjunctions(planets),
        "vargas": vargas,
        "dasha": {
            **{k: v for k, v in dasha.items() if k != "periods"},
            "periods": [p.to_dict(3) for p in dasha["periods"]],
            "current": [{"lord": p.lord, "level": p.level, "start": p.start.isoformat(), "end": p.end.isoformat()} for p in current],
            "reliable": time_known,
        },
        "uncertainty": uncertainty,
        "warnings": warnings,
    }


def _lagna_at(inp: BirthInput, utc: datetime) -> float:
    jd = ephemeris.julian_day_ut(utc)
    return ephemeris.sidereal_ascendant(jd, inp.latitude, inp.longitude, inp.ayanamsa)["ascendant"]


def _varga_stability(inp: BirthInput, utc: datetime, lagna_lon: float, planet_lons: dict[str, float]) -> dict[str, bool]:
    delta = timedelta(minutes=inp.time_uncertainty_minutes)
    early = _lagna_at(inp, utc - delta)
    late = _lagna_at(inp, utc + delta)
    out = {}
    for n in DIVISIONS:
        base = varga_sign(lagna_lon, n)
        out[f"D{n}"] = varga_sign(early, n) == base == varga_sign(late, n)
    return out


def _unknown_time_moon_range(inp: BirthInput) -> dict:
    """Moon sign / nakshatra at the start and end of the birth date (local)."""
    res = {}
    for label, tt in (("day_start", time(0, 0)), ("day_end", time(23, 59, 59))):
        r = resolve_birth_time(inp.birth_date, tt, tz_name=inp.tz_name, longitude=inp.longitude,
                               time_basis=inp.time_basis, fixed_offset_hours=inp.fixed_offset_hours)
        b, _ = ephemeris.sidereal_positions(ephemeris.julian_day_ut(r.utc), inp.ayanamsa, inp.node)
        m = b["moon"].longitude
        res[label] = {"moon_sign": int(m // 30), "nakshatra": int(m // NAKSHATRA_SPAN)}
    res["moon_sign_certain"] = res["day_start"]["moon_sign"] == res["day_end"]["moon_sign"]
    res["nakshatra_certain"] = res["day_start"]["nakshatra"] == res["day_end"]["nakshatra"]
    return res
