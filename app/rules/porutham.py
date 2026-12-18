"""South Indian Dasa Porutham (ten matches).

Counts start from the bride's (girl's) birth star / Moon sign, as in Tamil,
Telugu, Kannada and Kerala practice. Regional variants are selected with
`tradition`; every rule records its basis so the user can see exactly what was
checked. Results: "yes", "partial" (madhyamam), or "no".
"""

from __future__ import annotations

from ..engine.constants import SIGN_LORDS
from ..engine.dignity import natural_relationship
from .ashtakoota import count_inclusive, moon_facts
from .tables import (
    GANA_NAMES, NAKSHATRA_GANA, NAKSHATRA_RAJJU, NAKSHATRA_YONI, RAJJU_NAMES, SAME_STAR_ACCEPTED,
    SIGN_VASYA, VEDHA, YONI_ANIMALS, YONI_ENEMIES, YONI_SCORE,
)

SIGNIFICANCE = {
    "dina": "Health and day-to-day harmony.",
    "gana": "Temperament and nature.",
    "mahendra": "Prosperity and progeny.",
    "stree_deergha": "The bride's wellbeing and prosperity.",
    "yoni": "Physical and intimate compatibility.",
    "rasi": "Family growth and lineage.",
    "rasi_adhipathi": "Harmony between the families (sign lords).",
    "vasya": "Mutual attraction and affection.",
    "rajju": "Traditionally the most important: the longevity of the marriage bond.",
    "vedha": "Freedom from mutual affliction.",
}

NAMES = {
    "dina": "Dina Porutham", "gana": "Gana Porutham", "mahendra": "Mahendra Porutham",
    "stree_deergha": "Stree Deergha Porutham", "yoni": "Yoni Porutham", "rasi": "Rasi Porutham",
    "rasi_adhipathi": "Rasi Adhipathi Porutham", "vasya": "Vasya Porutham",
    "rajju": "Rajju Porutham", "vedha": "Vedha Porutham",
}

# Stree Deergha thresholds by tradition: (count needed for "yes", count for "partial")
STREE_DEERGHA = {"tamil": (13, 7), "telugu": (13, 9), "kannada": (13, 9), "kerala": (15, 7), "north_indian": (13, 9)}


def dasa_porutham(bride_moon: float, groom_moon: float, tradition: str = "tamil") -> dict:
    b, g = moon_facts(bride_moon), moon_facts(groom_moon)
    bn, gn = b["nakshatra"], g["nakshatra"]
    star_count = count_inclusive(bn, gn, 27)
    rasi_count = count_inclusive(b["sign"], g["sign"], 12)
    out = []

    def add(key, result, basis, note=None, regional=None):
        out.append({"key": key, "name": NAMES[key], "result": result, "basis": basis,
                    "significance": SIGNIFICANCE[key], "explanation": note or "", "regional": regional or ""})

    # 1. Dina
    if bn == gn:
        ok = bn in SAME_STAR_ACCEPTED
        add("dina", "yes" if ok else "no", {"count": star_count, "same_star": True},
            "Both share the same birth star. " + ("This star is on the traditional list where that is acceptable." if ok else "For this star the same-star match is traditionally avoided."),
            "The list of stars acceptable as a shared birth star differs between regions.")
    else:
        r = star_count % 9
        add("dina", "yes" if r in (0, 2, 4, 6, 8) else "no", {"count": star_count, "remainder_of_9": r},
            "Count from the bride's star to the groom's and divide by 9. Remainders 2, 4, 6, 8 and 0 are favourable.")

    # 2. Gana
    bg, gg = NAKSHATRA_GANA[bn], NAKSHATRA_GANA[gn]
    if bg == gg:
        res = "yes"
    elif {bg, gg} == {0, 1}:
        res = "yes" if gg == 0 else "partial"
    else:
        res = "no"
    add("gana", res, {"bride": GANA_NAMES[bg], "groom": GANA_NAMES[gg]},
        "Same gana is best. Deva with Manushya is acceptable. Rakshasa with Deva or Manushya is traditionally avoided.",
        "Some regions accept a Rakshasa groom with a Manushya bride when other factors are strong.")

    # 3. Mahendra
    add("mahendra", "yes" if star_count in (4, 7, 10, 13, 16, 19, 22, 25) else "no", {"count": star_count},
        "Favourable when the groom's star is the 4th, 7th, 10th, 13th, 16th, 19th, 22nd or 25th from the bride's.")

    # 4. Stree Deergha
    full, part = STREE_DEERGHA.get(tradition, STREE_DEERGHA["tamil"])
    res = "yes" if star_count > full else ("partial" if star_count > part else "no")
    add("stree_deergha", res, {"count": star_count, "needed_for_full": full + 1},
        f"The groom's star should be more than {full} stars from the bride's.",
        "The required distance differs: 13 in Tamil Nadu, Andhra and Karnataka; 15 in parts of Kerala.")

    # 5. Yoni
    by, gy = NAKSHATRA_YONI[bn], NAKSHATRA_YONI[gn]
    if frozenset((by[0], gy[0])) in YONI_ENEMIES and by[0] != gy[0]:
        res = "no"
    elif by[0] == gy[0] or YONI_SCORE[gy[0]][by[0]] >= 2:
        res = "yes"
    else:
        res = "partial"
    add("yoni", res, {"bride": YONI_ANIMALS[by[0]], "groom": YONI_ANIMALS[gy[0]]},
        "Natural-enemy animals do not match. The same animal, ideally male for the groom and female for the bride, is best.")

    # 6. Rasi
    if rasi_count == 1:
        res = "yes" if bn != gn else "partial"
    elif rasi_count in (7, 9, 10, 11):
        res = "yes"
    elif rasi_count in (3, 4, 5):
        res = "partial"
    else:  # 2, 6, 8, 12
        res = "no"
    add("rasi", res, {"count": rasi_count},
        "Counted from the bride's Moon sign to the groom's. 7th, 9th, 10th, 11th and the same sign (different stars) are favourable; 2/12 and 6/8 relations are avoided.",
        "Some traditions accept the 6/8 relation when the sign lords are friends.")

    # 7. Rasi Adhipathi
    bl, gl = SIGN_LORDS[b["sign"]], SIGN_LORDS[g["sign"]]
    r1, r2 = natural_relationship(bl, gl), natural_relationship(gl, bl)
    if bl == gl or (r1 == "friend" and r2 == "friend"):
        res = "yes"
    elif "enemy" in (r1, r2):
        res = "no"
    else:
        res = "partial"
    add("rasi_adhipathi", res, {"bride_lord": bl, "groom_lord": gl, "relations": [r1, r2]},
        "The lords of the two Moon signs should be the same planet or natural friends.")

    # 8. Vasya
    mutual = g["sign"] in SIGN_VASYA[b["sign"]] and b["sign"] in SIGN_VASYA[g["sign"]]
    one_way = g["sign"] in SIGN_VASYA[b["sign"]] or b["sign"] in SIGN_VASYA[g["sign"]]
    res = "yes" if (mutual or one_way) else ("yes" if b["sign"] == g["sign"] else "no")
    add("vasya", res, {"bride_sign": b["sign"], "groom_sign": g["sign"], "mutual": mutual},
        "Favourable when one partner's Moon sign is 'vasya' (attracted) to the other's.")

    # 9. Rajju
    br, gr = NAKSHATRA_RAJJU[bn], NAKSHATRA_RAJJU[gn]
    add("rajju", "no" if br == gr else "yes", {"bride": RAJJU_NAMES[br], "groom": RAJJU_NAMES[gr]},
        "Both stars in the same Rajju group is Rajju dosham, traditionally the most serious mismatch.",
        "Some texts allow exceptions when both stars belong to the same sign, or when other poruthams are strong.")

    # 10. Vedha
    vedha = frozenset((bn, gn)) in VEDHA
    add("vedha", "no" if vedha else "yes", {"pair_is_vedha": vedha},
        "Certain star pairs obstruct each other (vedha). A vedha pair is avoided.")

    matched = sum(1 for p in out if p["result"] == "yes")
    partial = sum(1 for p in out if p["result"] == "partial")
    return {
        "method": "dasa_porutham",
        "tradition": tradition,
        "matched": matched,
        "partial": partial,
        "total": 10,
        "poruthams": out,
        "rajju_dosham": br == gr,
        "vedha_dosham": vedha,
        "note": "Traditionally Rajju and Dina/Gana/Mahendra/Stree Deergha carry the most weight. A count of matches alone does not decide a marriage.",
    }
