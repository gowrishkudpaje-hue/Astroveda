from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from ..interpretation.compatibility import DISCLAIMER, strengths_and_concerns, themes
from ..rules.taara import taara_match
from ..rules.ashtakoota import ashtakoota
from ..rules.dosha import dasa_sandhi, mangal_dosha, papasamyam, seventh_house
from ..rules.porutham import dasa_porutham
from ..schemas import BirthData, ChartSettings
from .chart import ENGINE_VERSION, run_chart

router = APIRouter(prefix="/api/v1/match", tags=["match"])

MATCH_VERSION = "1.0.0"


class Person(BirthData):
    name: str = Field("", max_length=120)


class MatchRequest(BaseModel):
    bride: Person
    groom: Person
    tradition: Literal["north_indian", "tamil", "telugu", "kannada", "kerala"] = "north_indian"
    settings: ChartSettings = ChartSettings()


def _summary(chart: dict, name: str) -> dict:
    return {
        "name": name,
        "lagna_sign": chart["lagna"]["sign"] if chart["lagna"]["reliable"] else None,
        "moon_sign": chart["rashi"]["sign"],
        "nakshatra": chart["janma_nakshatra"]["index"],
        "pada": chart["janma_nakshatra"]["pada"],
        "birth_time_known": chart["uncertainty"]["birth_time_known"],
        "moon_sign_certain": chart["uncertainty"].get("moon_sign_certain", True),
        "nakshatra_certain": chart["uncertainty"].get("nakshatra_certain", True),
    }


def build_report(req: MatchRequest) -> dict:
    bride_c = run_chart(req.bride, req.settings)
    groom_c = run_chart(req.groom, req.settings)
    bm, gm = bride_c["planets"]["moon"]["longitude"], groom_c["planets"]["moon"]["longitude"]
    ak = ashtakoota(bm, gm)
    por_trad = "tamil" if req.tradition == "north_indian" else req.tradition
    dp = dasa_porutham(bm, gm, por_trad)
    now = datetime.now(timezone.utc)
    doshas = {
        "bride": {"mangal": mangal_dosha(bride_c, req.tradition), "papasamyam": papasamyam(bride_c)},
        "groom": {"mangal": mangal_dosha(groom_c, req.tradition), "papasamyam": papasamyam(groom_c)},
    }
    b_md, g_md = doshas["bride"]["mangal"], doshas["groom"]["mangal"]
    mutual = b_md["present"] and g_md["present"]
    papa_b, papa_g = doshas["bride"]["papasamyam"]["points"], doshas["groom"]["papasamyam"]["points"]
    warnings = []
    for role, c in (("bride", bride_c), ("groom", groom_c)):
        u = c["uncertainty"]
        if not u["birth_time_known"]:
            warnings.append(f"The {role}'s birth time is unknown: Lagna-based checks were skipped and dasha dates are approximate.")
            if u.get("nakshatra_certain") is False:
                warnings.append(f"The {role}'s nakshatra changed during the birth date, so koota and porutham results may be wrong.")
    return {
        "match_version": MATCH_VERSION,
        "engine_version": ENGINE_VERSION,
        "tradition": req.tradition,
        "porutham_rules": por_trad,
        "bride": _summary(bride_c, req.bride.name),
        "groom": _summary(groom_c, req.groom.name),
        "ashtakoota": ak,
        "taara": taara_match(bride_c["janma_nakshatra"]["index"], groom_c["janma_nakshatra"]["index"]),
        "porutham": dp,
        "doshas": {
            **doshas,
            "mangal_mutual_cancellation": mutual,
            "papasamyam": {
                "bride_points": papa_b, "groom_points": papa_g,
                "balanced": papa_g >= papa_b,
                "rule": "Kerala practice: the groom's malefic points should be equal to or greater than the bride's.",
            },
            "nadi": ak["doshas"]["nadi"],
            "bhakoot": ak["doshas"]["bhakoot"],
            "rajju": dp["rajju_dosham"],
            "vedha": dp["vedha_dosham"],
            "dasa_sandhi": dasa_sandhi(bride_c, groom_c, now),
        },
        "seventh_house": {"bride": seventh_house(bride_c), "groom": seventh_house(groom_c)},
        "themes": themes(ak, dp, doshas),
        "highlights": strengths_and_concerns(ak, dp),
        "current_dasha": {"bride": bride_c["dasha"]["current"], "groom": groom_c["dasha"]["current"]},
        "warnings": warnings,
        "disclaimer": DISCLAIMER,
        "settings": bride_c["settings"],
    }


@router.post("/compute")
def compute(req: MatchRequest) -> dict:
    """Stateless compatibility calculation; nothing is stored."""
    return build_report(req)
