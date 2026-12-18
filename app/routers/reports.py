"""PDF reports. Built from the request, returned, and not stored."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter
from fastapi.responses import Response
from pydantic import BaseModel, Field

from ..reports.horoscope_pdf import build_horoscope_pdf
from ..schemas import BirthData, ChartSettings, Tradition
from .chart import run_chart
from .insights import Place, _tz

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])


class HoroscopeReportRequest(BaseModel):
    birth: BirthData
    settings: ChartSettings = ChartSettings()
    name: str = Field(..., min_length=1, max_length=120)
    place_name: str = Field("", max_length=200)
    chart_style: Literal["north", "south"] = "north"
    tradition: Tradition = "north_indian"
    place: Place | None = None  # where the reader is now: sets "today" for transits and outlooks


def _filename(name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-")[:40] or "report"
    return f"AstroVeda-{slug}.pdf"


@router.post("/horoscope", response_class=Response)
def horoscope(req: HoroscopeReportRequest) -> Response:
    chart = run_chart(req.birth, req.settings)
    tz_name = req.place.timezone if req.place else (req.birth.timezone or "UTC")
    _tz(tz_name)
    pdf = build_horoscope_pdf(chart, name=req.name.strip(), place_name=req.place_name.strip() or "the given place",
                              style=req.chart_style, tradition=req.tradition, now=datetime.now(timezone.utc),
                              tz_name=tz_name)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{_filename(req.name)}"',
                             "Cache-Control": "no-store"})
