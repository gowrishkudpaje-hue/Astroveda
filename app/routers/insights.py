"""Phase 4 endpoints: Panchangam, transits, dasha readings and rule-based outlooks.

All are stateless: birth details are sent with the request, used for the
calculation and not stored.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, HTTPException, Query
from typing import Literal

from pydantic import BaseModel, Field

from ..engine.panchang import PanchangInput, compute_panchang
from ..engine.transits import compute_transits
from ..interpretation.dasha_meanings import dasha_readings
from ..interpretation.long_range import long_range_outlook
from ..interpretation.predictions import daily_outlook, monthly_outlook
from ..interpretation.texts import DISCLAIMER
from ..rules.muhurta import find_muhurtas
from ..schemas import Ayanamsa, BirthData, ChartSettings
from .chart import run_chart

router = APIRouter(prefix="/api/v1", tags=["insights"])
INSIGHTS_VERSION = "1.0.0"


def _tz(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise HTTPException(422, f"Unknown time zone '{name}'") from exc


def _check_date(d: date) -> date:
    if not date(1800, 1, 2) <= d <= date(2399, 12, 30):
        raise HTTPException(422, "Date must be between 1800 and 2399 (ephemeris range).")
    return d


class Place(BaseModel):
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    timezone: str = Field(..., min_length=1, max_length=64)


class InsightRequest(BaseModel):
    birth: BirthData
    settings: ChartSettings = ChartSettings()
    place: Place | None = None  # where the user is now (defaults to birthplace)
    on: date | None = None  # day for daily outlook / panchang (defaults to today at that place)
    year: int | None = Field(None, ge=1800, le=2399)
    month: int | None = Field(None, ge=1, le=12)
    years: Literal[1, 5, 10] = 1


def _place(req: InsightRequest) -> Place:
    if req.place:
        return req.place
    if not req.birth.timezone:
        raise HTTPException(422, "A current place with a time zone is required.")
    return Place(latitude=req.birth.latitude, longitude=req.birth.longitude, timezone=req.birth.timezone)


@router.get("/panchang")
def panchang(
    latitude: float = Query(..., ge=-90, le=90),
    longitude: float = Query(..., ge=-180, le=180),
    timezone_name: str = Query(..., alias="timezone", max_length=64),
    on: date | None = None,
    ayanamsa: Ayanamsa = "lahiri",
) -> dict:
    tz = _tz(timezone_name)
    d = _check_date(on or datetime.now(tz).date())
    out = compute_panchang(PanchangInput(d, latitude, longitude, timezone_name, ayanamsa))
    out["version"] = INSIGHTS_VERSION
    return out


@router.post("/transits")
def transits(req: InsightRequest) -> dict:
    chart = run_chart(req.birth, req.settings)
    out = compute_transits(chart, datetime.now(timezone.utc), req.settings.ayanamsa, req.settings.node)
    out["natal_moon"] = chart["rashi"]
    out["moon_sign_certain"] = chart["uncertainty"].get("moon_sign_certain", True)
    out["disclaimer"] = DISCLAIMER
    out["version"] = INSIGHTS_VERSION
    return out


@router.post("/dasha/readings")
def readings(req: InsightRequest) -> dict:
    chart = run_chart(req.birth, req.settings)
    out = dasha_readings(chart)
    out["disclaimer"] = DISCLAIMER
    out["version"] = INSIGHTS_VERSION
    return out


@router.post("/predictions/daily")
def daily(req: InsightRequest) -> dict:
    chart = run_chart(req.birth, req.settings)
    pl = _place(req)
    tz = _tz(pl.timezone)
    d = _check_date(req.on or datetime.now(tz).date())
    out = daily_outlook(chart, d, pl.latitude, pl.longitude, pl.timezone, req.settings.ayanamsa, req.settings.node)
    out["version"] = INSIGHTS_VERSION
    return out


@router.post("/predictions/monthly")
def monthly(req: InsightRequest) -> dict:
    chart = run_chart(req.birth, req.settings)
    pl = _place(req)
    now = datetime.now(_tz(pl.timezone))
    y, m = req.year or now.year, req.month or now.month
    out = monthly_outlook(chart, y, m, pl.timezone, req.settings.ayanamsa, req.settings.node)
    out["version"] = INSIGHTS_VERSION
    return out


@router.post("/predictions/range")
def long_range(req: InsightRequest) -> dict:
    """years=1: the calendar year `year`, or the next 12 months from this month when no year is given.
    years=5 or 10: from today, year by year."""
    chart = run_chart(req.birth, req.settings)
    pl = _place(req)
    today = datetime.now(_tz(pl.timezone)).date()
    if req.years == 1:
        # A given calendar year, or else the next 12 months starting this month.
        start = date(req.year, 1, 1) if req.year else date(today.year, today.month, 1)
    else:
        start = today
    if start.year + req.years > 2399:
        raise HTTPException(422, "The window goes past 2399 (ephemeris range).")
    out = long_range_outlook(chart, start, req.years, req.settings.ayanamsa, req.settings.node)
    out["version"] = INSIGHTS_VERSION
    return out


class MuhurtaRequest(BaseModel):
    event: Literal["marriage", "griha_pravesha", "travel", "vehicle", "business", "property", "naming"]
    place: Place
    start: date | None = None  # defaults to today at that place
    days: int = Field(60, ge=1, le=92)
    birth: BirthData | None = None  # optional: adds Tarabala and Chandrabala for this person
    settings: ChartSettings = ChartSettings()
    direction: Literal["east", "west", "north", "south"] | None = None  # travel only


@router.post("/muhurta")
def muhurta(req: MuhurtaRequest) -> dict:
    """Good dates and time windows for an event, from general panchanga rules."""
    tz = _tz(req.place.timezone)
    start = _check_date(req.start or datetime.now(tz).date())
    _check_date(start + timedelta(days=req.days))
    natal_nak = natal_moon = None
    if req.birth:
        chart = run_chart(req.birth, req.settings)
        natal_nak = chart["janma_nakshatra"]["index"]
        natal_moon = chart["rashi"]["sign"]
    out = find_muhurtas(req.event, start, req.days, req.place.latitude, req.place.longitude, req.place.timezone,
                        req.settings.ayanamsa, natal_nak, natal_moon, req.direction)
    out["disclaimer"] = DISCLAIMER
    out["version"] = INSIGHTS_VERSION
    return out
