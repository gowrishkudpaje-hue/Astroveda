"""Divisional (varga) chart rules per Brihat Parashara Hora Shastra (BPHS), ch. 6.

Each function maps a sidereal longitude (0..360) to the sign index (0..11) that
the point occupies in the given division. These are the standard Parashari
rules used by mainstream Indian software (e.g. Jagannatha Hora "Parasara"
variants). Where traditions disagree, the alternative is documented.
"""

from __future__ import annotations

import math

from .constants import DIVISIONS, FIXED, MOVABLE, SIGN_MODALITY

EPS = 1e-9


def _split(lon: float) -> tuple[int, float]:
    lon = lon % 360.0
    sign = int(lon // 30.0)
    deg = lon - sign * 30.0
    return sign, deg


def _part(deg: float, n: int) -> int:
    """0-based index of the equal part of a 30° sign a degree falls in."""
    idx = int(math.floor((deg + EPS) / (30.0 / n))) if deg > 0 else 0
    return min(idx, n - 1)


def _is_odd(sign: int) -> bool:
    # Aries (index 0) is the 1st sign, an odd sign.
    return sign % 2 == 0


def d1(lon: float) -> int:
    return _split(lon)[0]


def d2_hora(lon: float) -> int:
    """Parashara Hora: odd signs 0-15° Sun (Leo), 15-30° Moon (Cancer);
    even signs 0-15° Moon (Cancer), 15-30° Sun (Leo)."""
    sign, deg = _split(lon)
    first_half = deg < 15.0
    if _is_odd(sign):
        return 4 if first_half else 3
    return 3 if first_half else 4


def d3_drekkana(lon: float) -> int:
    """Parashara Drekkana: 1st decanate same sign, 2nd the 5th, 3rd the 9th."""
    sign, deg = _split(lon)
    return (sign + [0, 4, 8][_part(deg, 3)]) % 12


def d7_saptamsa(lon: float) -> int:
    """Odd signs count from the sign itself; even signs from the 7th sign."""
    sign, deg = _split(lon)
    start = sign if _is_odd(sign) else (sign + 6) % 12
    return (start + _part(deg, 7)) % 12


def d9_navamsa(lon: float) -> int:
    """Fire signs start from Aries, earth from Capricorn, air from Libra,
    water from Cancer. Equivalent to a continuous count of 3°20' arcs."""
    sign, deg = _split(lon)
    start = [0, 9, 6, 3][sign % 4]
    return (start + _part(deg, 9)) % 12


def d10_dashamsa(lon: float) -> int:
    """Odd signs count from the sign itself; even signs from the 9th sign."""
    sign, deg = _split(lon)
    start = sign if _is_odd(sign) else (sign + 8) % 12
    return (start + _part(deg, 10)) % 12


def d12_dwadasamsa(lon: float) -> int:
    """Counted from the sign itself."""
    sign, deg = _split(lon)
    return (sign + _part(deg, 12)) % 12


def d16_shodasamsa(lon: float) -> int:
    """Movable signs from Aries, fixed from Leo, dual from Sagittarius."""
    sign, deg = _split(lon)
    start = {MOVABLE: 0, FIXED: 4}.get(SIGN_MODALITY[sign], 8)
    return (start + _part(deg, 16)) % 12


def d20_vimsamsa(lon: float) -> int:
    """Movable signs from Aries, fixed from Sagittarius, dual from Leo."""
    sign, deg = _split(lon)
    start = {MOVABLE: 0, FIXED: 8}.get(SIGN_MODALITY[sign], 4)
    return (start + _part(deg, 20)) % 12


def d24_chaturvimsamsa(lon: float) -> int:
    """Odd signs from Leo, even signs from Cancer."""
    sign, deg = _split(lon)
    start = 4 if _is_odd(sign) else 3
    return (start + _part(deg, 24)) % 12


# Trimsamsa: unequal divisions ruled by the five tara grahas.
# Odd signs: Mars 5°, Saturn 5°, Jupiter 8°, Mercury 7°, Venus 5°
#   -> Aries, Aquarius, Sagittarius, Gemini, Libra
# Even signs: Venus 5°, Mercury 7°, Jupiter 8°, Saturn 5°, Mars 5°
#   -> Taurus, Virgo, Pisces, Capricorn, Scorpio
_TRIMSAMSA_ODD = [(5.0, 0), (10.0, 10), (18.0, 8), (25.0, 2), (30.0, 6)]
_TRIMSAMSA_EVEN = [(5.0, 1), (12.0, 5), (20.0, 11), (25.0, 9), (30.0, 7)]


def d30_trimsamsa(lon: float) -> int:
    sign, deg = _split(lon)
    table = _TRIMSAMSA_ODD if _is_odd(sign) else _TRIMSAMSA_EVEN
    for upper, target in table:
        if deg < upper:
            return target
    return table[-1][1]


def d60_shashtiamsa(lon: float) -> int:
    """BPHS: take the degrees in the sign, double them, take the integer part,
    add 1 and count that many signs from the sign itself."""
    sign, deg = _split(lon)
    return (sign + _part(deg, 60)) % 12


DIVISION_FUNCS = {
    1: d1,
    2: d2_hora,
    3: d3_drekkana,
    7: d7_saptamsa,
    9: d9_navamsa,
    10: d10_dashamsa,
    12: d12_dwadasamsa,
    16: d16_shodasamsa,
    20: d20_vimsamsa,
    24: d24_chaturvimsamsa,
    30: d30_trimsamsa,
    60: d60_shashtiamsa,
}
assert sorted(DIVISION_FUNCS) == sorted(DIVISIONS)


def varga_sign(lon: float, division: int) -> int:
    try:
        return DIVISION_FUNCS[division](lon)
    except KeyError as exc:  # pragma: no cover - guarded by API validation
        raise ValueError(f"Unsupported division D{division}") from exc
