"""Planetary dignity per BPHS (exaltation, moolatrikona, own sign, natural
relationship with the sign lord, debilitation)."""

from __future__ import annotations

from .constants import (
    EXALTATION,
    MOOLATRIKONA,
    NATURAL_ENEMIES,
    NATURAL_FRIENDS,
    OWN_SIGNS,
    SIGN_LORDS,
)


def natural_relationship(planet: str, other: str) -> str:
    if planet == other:
        return "self"
    if planet not in NATURAL_FRIENDS or other not in NATURAL_FRIENDS:
        return "n/a"
    if other in NATURAL_FRIENDS[planet]:
        return "friend"
    if other in NATURAL_ENEMIES[planet]:
        return "enemy"
    return "neutral"


def dignity(planet: str, sign: int, deg_in_sign: float) -> str:
    """Return one of: exalted, debilitated, moolatrikona, own, friend,
    neutral, enemy (nodes: exalted/debilitated/neutral only)."""
    ex = EXALTATION.get(planet)
    if ex is not None:
        if sign == ex[0]:
            return "exalted"
        if sign == (ex[0] + 6) % 12:
            return "debilitated"
    if planet in ("rahu", "ketu"):
        return "neutral"
    mt = MOOLATRIKONA.get(planet)
    if mt and sign == mt[0] and mt[1] <= deg_in_sign < mt[2]:
        return "moolatrikona"
    if sign in OWN_SIGNS.get(planet, []):
        return "own"
    return natural_relationship(planet, SIGN_LORDS[sign])
