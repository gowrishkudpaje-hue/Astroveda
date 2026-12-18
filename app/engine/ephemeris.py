"""Thin wrapper over the Swiss Ephemeris (pyswisseph).

All astronomical numbers in the application originate here. The Swiss
Ephemeris data files (sepl_18.se1 / semo_18.se1, years 1800-2399) are used when
present; otherwise the built-in Moshier ephemeris (~1" precision) is used and
reported in the chart's calculation settings.
"""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import swisseph as swe

_lock = threading.Lock()  # swisseph keeps global state (sidereal mode, path)

AYANAMSAS = {
    "lahiri": swe.SIDM_LAHIRI,
    # Lahiri variant (VP285). Matches Drik Panchang sankranti timings within ~2 min.
    "lahiri_vp285": swe.SIDM_LAHIRI_VP285,
    "raman": swe.SIDM_RAMAN,
    "krishnamurti": swe.SIDM_KRISHNAMURTI,
    "true_chitrapaksha": swe.SIDM_TRUE_CITRA,
}

_PLANET_IDS = {
    "sun": swe.SUN,
    "moon": swe.MOON,
    "mars": swe.MARS,
    "mercury": swe.MERCURY,
    "jupiter": swe.JUPITER,
    "venus": swe.VENUS,
    "saturn": swe.SATURN,
}

_DEFAULT_EPHE = Path(__file__).resolve().parents[2] / "ephe"
EPHE_PATH = os.environ.get("SE_EPHE_PATH", str(_DEFAULT_EPHE))
swe.set_ephe_path(EPHE_PATH)


def ephemeris_source() -> str:
    has_files = Path(EPHE_PATH, "sepl_18.se1").exists() and Path(EPHE_PATH, "semo_18.se1").exists()
    return "swiss_ephemeris_files" if has_files else "moshier"


@dataclass
class BodyPosition:
    key: str
    longitude: float  # sidereal, degrees 0..360
    latitude: float
    speed: float  # degrees / day in longitude
    distance_au: float | None


def julian_day_ut(dt_utc: datetime) -> float:
    dt_utc = dt_utc.astimezone(timezone.utc)
    hour = dt_utc.hour + dt_utc.minute / 60 + (dt_utc.second + dt_utc.microsecond / 1e6) / 3600
    return swe.julday(dt_utc.year, dt_utc.month, dt_utc.day, hour, swe.GREG_CAL)


def _flags() -> int:
    base = swe.FLG_SWIEPH if ephemeris_source() == "swiss_ephemeris_files" else swe.FLG_MOSEPH
    return base | swe.FLG_SIDEREAL | swe.FLG_SPEED


def sidereal_positions(jd_ut: float, ayanamsa: str = "lahiri", node: str = "mean") -> tuple[dict[str, BodyPosition], float]:
    """Return sidereal positions of the nine grahas and the ayanamsa value."""
    if ayanamsa not in AYANAMSAS:
        raise ValueError(f"Unsupported ayanamsa '{ayanamsa}'")
    with _lock:
        swe.set_sid_mode(AYANAMSAS[ayanamsa])
        flags = _flags()
        out: dict[str, BodyPosition] = {}
        for key, pid in _PLANET_IDS.items():
            xx, _ = swe.calc_ut(jd_ut, pid, flags)
            out[key] = BodyPosition(key, xx[0] % 360.0, xx[1], xx[3], xx[2])
        node_id = swe.MEAN_NODE if node == "mean" else swe.TRUE_NODE
        xx, _ = swe.calc_ut(jd_ut, node_id, flags)
        rahu_lon = xx[0] % 360.0
        out["rahu"] = BodyPosition("rahu", rahu_lon, 0.0, xx[3], None)
        out["ketu"] = BodyPosition("ketu", (rahu_lon + 180.0) % 360.0, 0.0, xx[3], None)
        ayan = swe.get_ayanamsa_ex_ut(jd_ut, flags & ~swe.FLG_SIDEREAL & ~swe.FLG_SPEED)[1]
    return out, ayan


def sidereal_ascendant(jd_ut: float, lat: float, lon: float, ayanamsa: str = "lahiri") -> dict[str, float]:
    """Sidereal Lagna and MC. House system 'W' (whole sign) is requested; only
    the ascendant/MC values are used, house placement is sign based."""
    if not -66.5 <= lat <= 66.5:
        # Ascendant is ill-defined near the poles; Swiss Ephemeris will still
        # return values but they are unreliable.
        pass
    with _lock:
        swe.set_sid_mode(AYANAMSAS[ayanamsa])
        flags = _flags() & ~swe.FLG_SPEED
        _cusps, ascmc = swe.houses_ex(jd_ut, lat, lon, b"W", flags)
    return {"ascendant": ascmc[0] % 360.0, "mc": ascmc[1] % 360.0}


def sun_rise_set(jd_ut_start: float, lat: float, lon: float, alt_m: float = 0.0) -> tuple[float | None, float | None]:
    """Next sunrise and sunset after jd_ut_start (upper limb, with refraction,
    the convention used by most Indian panchangas)."""
    geopos = (lon, lat, alt_m)
    with _lock:
        flags = swe.FLG_SWIEPH if ephemeris_source() == "swiss_ephemeris_files" else swe.FLG_MOSEPH
        try:
            r = swe.rise_trans(jd_ut_start, swe.SUN, swe.CALC_RISE, geopos, 0, 0, flags)
            rise = r[1][0] if r[0] == 0 else None
            s = swe.rise_trans(jd_ut_start, swe.SUN, swe.CALC_SET, geopos, 0, 0, flags)
            sett = s[1][0] if s[0] == 0 else None
        except swe.Error:
            return None, None
    return rise, sett


def jd_to_datetime(jd_ut: float) -> datetime:
    y, m, d, h = swe.revjul(jd_ut, swe.GREG_CAL)
    hours = int(h)
    minutes_f = (h - hours) * 60
    minutes = int(minutes_f)
    seconds_f = (minutes_f - minutes) * 60
    seconds = int(seconds_f)
    micro = int(round((seconds_f - seconds) * 1e6))
    if micro >= 1_000_000:
        micro = 999_999
    return datetime(y, m, d, hours, minutes, seconds, micro, tzinfo=timezone.utc)


def sidereal_longitude(jd_ut: float, planet: str, ayanamsa: str = "lahiri", node: str = "mean") -> float:
    """Sidereal longitude of one graha (fast path for searches)."""
    with _lock:
        swe.set_sid_mode(AYANAMSAS[ayanamsa])
        flags = _flags() & ~swe.FLG_SPEED
        if planet in ("rahu", "ketu"):
            xx, _ = swe.calc_ut(jd_ut, swe.MEAN_NODE if node == "mean" else swe.TRUE_NODE, flags)
            lon = xx[0] % 360.0
            return lon if planet == "rahu" else (lon + 180.0) % 360.0
        xx, _ = swe.calc_ut(jd_ut, _PLANET_IDS[planet], flags)
        return xx[0] % 360.0
