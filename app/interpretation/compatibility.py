"""Traditional-theme summaries for a compatibility report.

Rule-based text derived ONLY from calculated koota/porutham/dosha results.
Every theme lists the factors it rests on. No scores, dates or placements are
invented here, and nothing is phrased as a prediction.
"""

from __future__ import annotations

DISCLAIMER = (
    "Astrological compatibility is a traditional system of reflection. It is not scientifically "
    "established as a way to predict relationship outcomes. Mutual consent, communication, shared "
    "values and respect matter most. No marriage should be accepted or rejected on these results alone."
)


def _koota(ak: dict, key: str) -> dict:
    return next(k for k in ak["kootas"] if k["key"] == key)


def _por(dp: dict, key: str) -> dict:
    return next(p for p in dp["poruthams"] if p["key"] == key)


def _level(score: float, mx: float) -> str:
    r = score / mx
    return "supportive" if r >= 0.75 else "mixed" if r >= 0.4 else "challenging"


def themes(ak: dict, dp: dict, doshas: dict) -> list[dict]:
    gm, bh, gana, yoni, nadi, tara, vashya = (_koota(ak, k) for k in ("graha_maitri", "bhakoot", "gana", "yoni", "nadi", "tara", "vashya"))
    out = []

    def add(key, title, factors, level, text):
        out.append({"key": key, "title": title, "level": level, "factors": factors, "text": text})

    lvl = _level(gm["score"] + bh["score"], 12)
    add("emotional", "Emotional connection", ["Graha Maitri", "Bhakoot", "Moon signs"], lvl,
        {"supportive": "Traditionally, friendly Moon-sign lords and a harmonious sign relation are read as natural emotional understanding.",
         "mixed": "Traditionally read as an emotional bond that grows with conscious effort and patience.",
         "challenging": "Traditional texts flag differing emotional rhythms here; open conversation about feelings is the usual advice."}[lvl])
    lvl = _level(gm["score"] + vashya["score"], 7)
    add("communication", "Communication", ["Graha Maitri", "Vashya"], lvl,
        {"supportive": "Traditionally associated with easy rapport and mutual influence.",
         "mixed": "Traditionally read as workable communication that benefits from listening and clarity.",
         "challenging": "Traditionally read as differing styles of expression; agreeing on how to discuss disagreements helps."}[lvl])
    lvl = _level(gana["score"], 6)
    add("understanding", "Mutual understanding", ["Gana", "Gana Porutham"], lvl,
        {"supportive": "Similar temperaments (gana) are traditionally seen as easing daily understanding.",
         "mixed": "Somewhat different temperaments; traditionally balanced by tolerance.",
         "challenging": "Traditionally seen as contrasting temperaments that need deliberate mutual adjustment."}[lvl])
    lvl = _level(tara["score"], 3)
    add("values", "Shared values", ["Tara", "Dina Porutham"], lvl,
        {"supportive": "Traditionally read as compatible outlooks in everyday life.",
         "mixed": "Traditionally read as partly aligned outlooks.",
         "challenging": "Traditionally read as differing priorities; discussing values openly is advised."}[lvl])
    rasi_ad = _por(dp, "rasi_adhipathi")
    lvl = {"yes": "supportive", "partial": "mixed", "no": "challenging"}[rasi_ad["result"]]
    add("family", "Family expectations", ["Rasi Adhipathi Porutham", "Rasi Porutham"], lvl,
        {"supportive": "Sign-lord harmony is traditionally linked with smoother relations between families.",
         "mixed": "Traditionally read as neutral family dynamics.",
         "challenging": "Traditionally flags differing family expectations; early, honest discussion is the usual advice."}[lvl])
    lvl = "challenging" if bh["score"] == 0 else "supportive"
    add("finance", "Financial cooperation", ["Bhakoot", "Mahendra Porutham"], lvl,
        {"supportive": "No Bhakoot dosha; traditionally associated with shared prosperity.",
         "challenging": "Bhakoot dosha is traditionally linked with financial disagreement; clear joint planning is advised."}[lvl])
    lvl = "challenging" if (nadi["score"] == 0 or dp["rajju_dosham"]) else "supportive"
    add("long_term", "Long-term relationship themes", ["Nadi", "Rajju Porutham", "Stree Deergha"], lvl,
        {"supportive": "No Nadi or Rajju dosha; traditionally favourable for long-term stability.",
         "challenging": "Nadi and/or Rajju dosha are present, which traditions treat seriously. Check the listed cancellation conditions and consult a family astrologer if this matters to you."}[lvl])

    concerns = [k["name"] for k in ak["kootas"] if k["score"] == 0] + [p["name"] for p in dp["poruthams"] if p["result"] == "no"]
    for who in ("bride", "groom"):
        md = doshas[who]["mangal"]
        if md["present"] and not md["cancelled"]:
            concerns.append(f"Mangal dosha ({who})")
    add("challenges", "Potential challenges", concerns or ["None flagged"], "mixed" if concerns else "supportive",
        "Traditionally flagged factors: " + (", ".join(concerns) if concerns else "none of the standard doshas were found") + ".")
    add("guidance", "Relationship guidance", ["All of the above"], "mixed",
        "Traditional texts recommend weighing the whole picture rather than any single score. " + DISCLAIMER)
    return out


def strengths_and_concerns(ak: dict, dp: dict) -> dict:
    strengths = [f"{k['name']}: {k['score']:g}/{k['max']}" for k in ak["kootas"] if k["score"] >= 0.75 * k["max"]]
    strengths += [p["name"] for p in dp["poruthams"] if p["result"] == "yes"]
    concerns = [f"{k['name']}: {k['score']:g}/{k['max']}" for k in ak["kootas"] if k["score"] <= 0.25 * k["max"]]
    concerns += [p["name"] for p in dp["poruthams"] if p["result"] == "no"]
    return {"strengths": strengths, "concerns": concerns}
