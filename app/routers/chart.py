from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..engine.chart import BirthInput, compute_chart
from ..engine.timeconv import TimeConversionError
from ..schemas import BirthData, ChartRequest, ChartSettings

router = APIRouter(prefix="/api/v1/chart", tags=["chart"])

ENGINE_VERSION = "1.0.0"


def to_input(b: BirthData, s: ChartSettings) -> BirthInput:
    return BirthInput(
        birth_date=b.birth_date,
        birth_time=b.birth_time,
        latitude=b.latitude,
        longitude=b.longitude,
        tz_name=b.timezone,
        time_basis=b.time_basis,
        fixed_offset_hours=b.fixed_offset_hours,
        time_uncertainty_minutes=b.birth_time_uncertainty_minutes,
        ayanamsa=s.ayanamsa,
        node=s.node,
        dasha_year_days=s.dasha_year_days,
        include_node_aspects=s.include_node_aspects,
    )


def run_chart(b: BirthData, s: ChartSettings) -> dict:
    try:
        result = compute_chart(to_input(b, s))
    except TimeConversionError as exc:
        raise HTTPException(422, str(exc)) from exc
    result["engine_version"] = ENGINE_VERSION
    return result


@router.post("/compute")
def compute(req: ChartRequest) -> dict:
    """Stateless calculation. Nothing is stored; usable without signing in."""
    return run_chart(req, req.settings)
