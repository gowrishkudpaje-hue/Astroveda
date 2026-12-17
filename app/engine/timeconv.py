"""Civil time -> UT conversion with historical time-zone awareness.

Uses the IANA tz database (Python zoneinfo), which records historical offsets
such as India's 1942-45 war time (+06:30) and pre-1906 local zones.

For births before standard time was in general use, astrologers usually work
in Local Mean Time (LMT) of the birthplace. That is offered as an explicit
`time_basis="lmt"` option and the API warns when it is likely relevant.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class TimeConversionError(ValueError):
    pass


@dataclass
class ResolvedTime:
    utc: datetime
    offset_hours: float
    basis: str  # "zone" | "lmt" | "fixed"
    tz_name: str | None
    warnings: list[str] = field(default_factory=list)


def resolve_birth_time(
    birth_date: date,
    birth_time: time,
    *,
    tz_name: str | None,
    longitude: float,
    time_basis: str = "zone",
    fixed_offset_hours: float | None = None,
) -> ResolvedTime:
    local = datetime.combine(birth_date, birth_time)
    warnings: list[str] = []

    if time_basis == "lmt":
        offset = longitude / 15.0
        utc = (local - timedelta(hours=offset)).replace(tzinfo=timezone.utc)
        return ResolvedTime(utc, offset, "lmt", None, ["Using Local Mean Time of the birthplace."])

    if time_basis == "fixed":
        if fixed_offset_hours is None:
            raise TimeConversionError("fixed_offset_hours is required when time_basis is 'fixed'")
        utc = (local - timedelta(hours=fixed_offset_hours)).replace(tzinfo=timezone.utc)
        return ResolvedTime(utc, fixed_offset_hours, "fixed", None, [])

    if not tz_name:
        raise TimeConversionError("A time zone is required (resolve the birthplace first).")
    try:
        tz = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError as exc:
        raise TimeConversionError(f"Unknown time zone '{tz_name}'") from exc

    aware = local.replace(tzinfo=tz, fold=0)
    # Detect non-existent (spring-forward gap) and ambiguous (fall-back) local times.
    alt = local.replace(tzinfo=tz, fold=1)
    if aware.utcoffset() != alt.utcoffset():
        roundtrip = aware.astimezone(timezone.utc).astimezone(tz).replace(tzinfo=None)
        if roundtrip != local:
            warnings.append(
                "This local time did not exist on that date (clocks moved forward). "
                "Please double-check the recorded birth time."
            )
        else:
            warnings.append(
                "This local time occurred twice on that date (clocks moved back). "
                "The earlier occurrence was used."
            )
    utc = aware.astimezone(timezone.utc)
    offset = aware.utcoffset().total_seconds() / 3600.0

    if birth_date.year < 1950 and tz_name in INDIA_ZONES:
        warnings.append(
            "Births in India before 1950 may have been recorded in local or railway time "
            "rather than IST. If the recorded time is local time, choose Local Mean Time."
        )
    elif birth_date.year < 1900:
        warnings.append(
            "Standard time zones were not universal before 1900. Consider Local Mean Time."
        )
    return ResolvedTime(utc, offset, "zone", tz_name, warnings)


INDIA_ZONES = {"Asia/Kolkata", "Asia/Calcutta"}
