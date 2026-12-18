"""North Indian Ashtakoota (36 Guna Milan).

Inputs are the Moon's sidereal longitude for the bride and the groom. The
traditional rules are direction dependent (bride vs groom), so the caller
must say which chart plays which role.
"""

from __future__ import annotations

from ..engine.constants import NAKSHATRA_SPAN, SIGN_LORDS
from ..engine.dignity import natural_relationship
from .tables import (
    GANA_NAMES, GANA_SCORE, NADI_NAMES, NAKSHATRA_GANA, NAKSHATRA_NADI, NAKSHATRA_YONI,
    SIGN_VARNA, VARNA_NAMES, VASHYA_GROUPS, VASHYA_SCORE, YONI_ANIMALS, YONI_SCORE, vashya_group,
)

TARA_NAMES = ["Janma", "Sampat", "Vipat", "Kshema", "Pratyak", "Sadhaka", "Vadha", "Mitra", "Parama Mitra"]
BAD_TARAS = {3, 5, 7}


def moon_facts(moon_lon: float) -> dict:
    lon = moon_lon % 360.0
    sign = int(lon // 30)
    nak = int(lon // NAKSHATRA_SPAN)
    return {"longitude": lon, "sign": sign, "deg_in_sign": lon - sign * 30, "nakshatra": nak,
            "pada": int((lon - nak * NAKSHATRA_SPAN) // (NAKSHATRA_SPAN / 4)) + 1}


def count_inclusive(frm: int, to: int, n: int) -> int:
    """Traditional inclusive count: the starting item counts as 1."""
    return ((to - frm) % n) + 1


def _tara_number(frm: int, to: int) -> int:
    r = count_inclusive(frm, to, 27) % 9
    return 9 if r == 0 else r


def _maitri_points(a: str, b: str) -> float:
    if a == b:
        return 5.0
    ra, rb = natural_relationship(a, b), natural_relationship(b, a)
    s = {ra, rb}
    if s == {"friend"}:
        return 5.0
    if s == {"friend", "neutral"}:
        return 4.0
    if s == {"neutral"}:
        return 3.0
    if s == {"friend", "enemy"}:
        return 1.0
    if s == {"neutral", "enemy"}:
        return 0.5
    return 0.0


BHAKOOT_BAD = {(2, 12), (12, 2), (5, 9), (9, 5), (6, 8), (8, 6)}


def ashtakoota(bride_moon: float, groom_moon: float) -> dict:
    b, g = moon_facts(bride_moon), moon_facts(groom_moon)
    kootas = []

    # 1. Varna (1)
    bv, gv = SIGN_VARNA[b["sign"]], SIGN_VARNA[g["sign"]]
    kootas.append({
        "key": "varna", "name": "Varna", "max": 1, "score": 1.0 if gv >= bv else 0.0,
        "basis": {"bride": VARNA_NAMES[bv], "groom": VARNA_NAMES[gv]},
        "rule": "1 point when the groom's varna (from Moon sign) is equal to or higher than the bride's.",
    })

    # 2. Vashya (2)
    bg, gg = vashya_group(b["sign"], b["deg_in_sign"]), vashya_group(g["sign"], g["deg_in_sign"])
    kootas.append({
        "key": "vashya", "name": "Vashya", "max": 2, "score": VASHYA_SCORE[gg][bg],
        "basis": {"bride": VASHYA_GROUPS[bg], "groom": VASHYA_GROUPS[gg]},
        "rule": "Points from the Vashya group table (groom row, bride column).",
    })

    # 3. Tara (3)
    t_bg = _tara_number(b["nakshatra"], g["nakshatra"])
    t_gb = _tara_number(g["nakshatra"], b["nakshatra"])
    good = (t_bg not in BAD_TARAS) + (t_gb not in BAD_TARAS)
    kootas.append({
        "key": "tara", "name": "Tara (Dina)", "max": 3, "score": [0.0, 1.5, 3.0][good],
        "basis": {"bride_to_groom": TARA_NAMES[t_bg - 1], "groom_to_bride": TARA_NAMES[t_gb - 1]},
        "rule": "Count nakshatras each way, divide by 9. Remainders 3 (Vipat), 5 (Pratyak) and 7 (Vadha) are inauspicious. 1.5 points per auspicious direction.",
    })

    # 4. Yoni (4)
    by, gy = NAKSHATRA_YONI[b["nakshatra"]], NAKSHATRA_YONI[g["nakshatra"]]
    kootas.append({
        "key": "yoni", "name": "Yoni", "max": 4, "score": float(YONI_SCORE[gy[0]][by[0]]),
        "basis": {"bride": f"{YONI_ANIMALS[by[0]]} ({'female' if by[1] == 'f' else 'male'})",
                  "groom": f"{YONI_ANIMALS[gy[0]]} ({'female' if gy[1] == 'f' else 'male'})"},
        "rule": "Points from the 14-animal Yoni table; natural enemies score 0.",
    })

    # 5. Graha Maitri (5)
    bl, gl = SIGN_LORDS[b["sign"]], SIGN_LORDS[g["sign"]]
    kootas.append({
        "key": "graha_maitri", "name": "Graha Maitri", "max": 5, "score": _maitri_points(gl, bl),
        "basis": {"bride_lord": bl, "groom_lord": gl,
                  "groom_lord_sees_bride_lord_as": natural_relationship(gl, bl),
                  "bride_lord_sees_groom_lord_as": natural_relationship(bl, gl)},
        "rule": "Natural friendship of the Moon-sign lords: both friends 5, friend+neutral 4, both neutral 3, friend+enemy 1, neutral+enemy 0.5, both enemies 0.",
    })

    # 6. Gana (6)
    bgn, ggn = NAKSHATRA_GANA[b["nakshatra"]], NAKSHATRA_GANA[g["nakshatra"]]
    kootas.append({
        "key": "gana", "name": "Gana", "max": 6, "score": float(GANA_SCORE[ggn][bgn]),
        "basis": {"bride": GANA_NAMES[bgn], "groom": GANA_NAMES[ggn]},
        "rule": "Points from the Gana table (groom row, bride column).",
    })

    # 7. Bhakoot (7)
    bg_count = count_inclusive(b["sign"], g["sign"], 12)
    gb_count = count_inclusive(g["sign"], b["sign"], 12)
    bad = (bg_count, gb_count) in BHAKOOT_BAD
    kootas.append({
        "key": "bhakoot", "name": "Bhakoot", "max": 7, "score": 0.0 if bad else 7.0,
        "basis": {"relation": f"{bg_count}/{gb_count}"},
        "rule": "Moon signs in 2/12, 5/9 or 6/8 relation score 0; all others 7.",
    })

    # 8. Nadi (8)
    bn, gn = NAKSHATRA_NADI[b["nakshatra"]], NAKSHATRA_NADI[g["nakshatra"]]
    kootas.append({
        "key": "nadi", "name": "Nadi", "max": 8, "score": 0.0 if bn == gn else 8.0,
        "basis": {"bride": NADI_NAMES[bn], "groom": NADI_NAMES[gn]},
        "rule": "Same Nadi scores 0 (Nadi dosha); different Nadi scores 8.",
    })

    total = sum(k["score"] for k in kootas)

    # Traditional exceptions are reported, never silently applied to the score.
    exceptions = []
    if bn == gn:
        if b["nakshatra"] == g["nakshatra"] and b["sign"] != g["sign"]:
            exceptions.append({"dosha": "nadi", "text": "Same nakshatra but different Moon signs: many texts cancel Nadi dosha."})
        elif b["sign"] == g["sign"] and b["nakshatra"] != g["nakshatra"]:
            exceptions.append({"dosha": "nadi", "text": "Same Moon sign but different nakshatras: many texts cancel Nadi dosha."})
        elif b["nakshatra"] == g["nakshatra"] and b["pada"] != g["pada"]:
            exceptions.append({"dosha": "nadi", "text": "Same nakshatra with different padas: some texts cancel Nadi dosha."})
    if bad:
        if bl == gl:
            exceptions.append({"dosha": "bhakoot", "text": "Both Moon signs have the same lord: traditionally cancels Bhakoot dosha."})
        elif natural_relationship(bl, gl) == "friend" and natural_relationship(gl, bl) == "friend":
            exceptions.append({"dosha": "bhakoot", "text": "Moon-sign lords are mutual friends: traditionally cancels Bhakoot dosha."})

    if total >= 28:
        band = "Very good (28 or more)"
    elif total >= 18:
        band = "Acceptable (18 to 27)"
    else:
        band = "Below the traditional threshold of 18"
    return {
        "method": "ashtakoota",
        "total": total,
        "max": 36,
        "band": band,
        "kootas": kootas,
        "doshas": {"nadi": bn == gn, "bhakoot": bad},
        "exceptions": exceptions,
        "bride_moon": b,
        "groom_moon": g,
    }
