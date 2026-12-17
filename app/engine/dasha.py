"""Vimshottari dasha (Mahadasha / Antardasha / Pratyantardasha).

The starting dasha is the lord of the Moon's nakshatra. The balance at birth is
the unelapsed fraction of the nakshatra multiplied by that lord's years.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .constants import DASHA_SEQUENCE, DASHA_YEARS, NAKSHATRA_SPAN

TOTAL_YEARS = 120


@dataclass
class DashaPeriod:
    lord: str
    level: int  # 1 = maha, 2 = antar, 3 = pratyantar
    start: datetime
    end: datetime
    children: list["DashaPeriod"] = field(default_factory=list)

    def to_dict(self, depth: int = 3) -> dict:
        d = {
            "lord": self.lord,
            "level": self.level,
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
        }
        if depth > self.level and self.children:
            d["children"] = [c.to_dict(depth) for c in self.children]
        return d


def _seq_from(lord: str) -> list[str]:
    i = DASHA_SEQUENCE.index(lord)
    return DASHA_SEQUENCE[i:] + DASHA_SEQUENCE[:i]


def _subdivide(parent: DashaPeriod, max_level: int) -> None:
    if parent.level >= max_level:
        return
    total = parent.end - parent.start
    t = parent.start
    for lord in _seq_from(parent.lord):
        span = total * (DASHA_YEARS[lord] / TOTAL_YEARS)
        child = DashaPeriod(lord, parent.level + 1, t, t + span)
        _subdivide(child, max_level)
        parent.children.append(child)
        t = t + span
    parent.children[-1].end = parent.end  # absorb float rounding


def vimshottari(moon_longitude: float, birth_utc: datetime, *, year_days: float = 365.25, levels: int = 3) -> dict:
    nak_index = int((moon_longitude % 360.0) // NAKSHATRA_SPAN)
    elapsed_frac = ((moon_longitude % 360.0) - nak_index * NAKSHATRA_SPAN) / NAKSHATRA_SPAN
    first_lord = DASHA_SEQUENCE[nak_index % 9]
    year = timedelta(days=year_days)

    # The first mahadasha notionally began before birth.
    first_start = birth_utc - year * (DASHA_YEARS[first_lord] * elapsed_frac)
    periods: list[DashaPeriod] = []
    t = first_start
    for lord in _seq_from(first_lord):
        end = t + year * DASHA_YEARS[lord]
        p = DashaPeriod(lord, 1, t, end)
        _subdivide(p, levels)
        periods.append(p)
        t = end

    balance_years = DASHA_YEARS[first_lord] * (1 - elapsed_frac)
    return {
        "system": "vimshottari",
        "year_days": year_days,
        "birth_nakshatra_index": nak_index,
        "starting_lord": first_lord,
        "balance_at_birth_years": balance_years,
        "periods": periods,
    }


def current_periods(periods: list[DashaPeriod], at: datetime) -> list[DashaPeriod]:
    """Return the chain [maha, antar, pratyantar] active at `at`."""
    chain: list[DashaPeriod] = []
    level = periods
    while level:
        found = next((p for p in level if p.start <= at < p.end), None)
        if not found:
            break
        chain.append(found)
        level = found.children
    return chain
