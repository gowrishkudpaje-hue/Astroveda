"""Life-area outlooks (work, money, love, health, education, family).

Each area is tied to fixed houses and natural significators. For a given
moment the score adds up calculated facts only:

* where Jupiter, Saturn, Rahu and Ketu are transiting, counted from the natal
  Moon (and from the Lagna when the birth time is known): occupying or
  aspecting an area's houses;
* whether the running Mahadasha / Antardasha lords rule, occupy or signify the
  area, weighted by how well placed they are in the birth chart;
* Saturn cycles (Sade Sati, Ashtama Shani) for health and work.

The texts are fixed templates chosen from the level and the main driver. No
planet names are shown to the reader; the drivers are kept in `why` for
anyone who wants to check the working.
"""

from __future__ import annotations

from ..engine.transits import house_from

AREAS = [
    {"key": "career", "label": "Work & career", "houses": (10, 6, 11), "karakas": ("saturn", "sun", "mercury")},
    {"key": "finance", "label": "Money & finance", "houses": (2, 11, 9), "karakas": ("jupiter", "venus")},
    {"key": "love", "label": "Love & marriage", "houses": (7, 5), "karakas": ("venus",)},
    {"key": "health", "label": "Health", "houses": (1, 6, 8), "karakas": ("sun", "moon", "mars")},
    {"key": "education", "label": "Education & learning", "houses": (4, 5, 9), "karakas": ("mercury", "jupiter")},
    {"key": "family", "label": "Family & home", "houses": (4, 2), "karakas": ("moon",)},
]
UPACHAYA = {3, 6, 11}
ASPECTS = {"jupiter": (5, 7, 9), "saturn": (3, 7, 10), "rahu": (), "ketu": ()}
LEVEL_PT = {"supportive": 1.5, "mixed": 0.5, "challenging": -1.0}

TEXT = {
    "career": {
        "steady": "Work is steady with some openings. Good effort gets noticed; a good time to build skills and contacts.",
        "favourable": "A good time to push for growth at work: new responsibilities, recognition or a better role are traditionally easier to win.",
        "mixed": "Work has its ups and downs. Consistent effort brings results; avoid sudden job changes without a plan.",
        "careful": "Work may bring pressure, delays or friction with seniors. Keep a low profile, finish what you start and avoid hasty resignations.",
    },
    "finance": {
        "steady": "Finances are steady with modest gains. Keep saving regularly and avoid impulse spending.",
        "favourable": "Income and savings are traditionally well supported. A good time to build savings and make planned investments.",
        "mixed": "Money matters need attention. Stick to a budget and check details before big purchases.",
        "careful": "Expenses can rise or money can get stuck. Avoid lending, speculation and large risks; keep an emergency fund.",
    },
    "love": {
        "steady": "Relationships are comfortable and steady. Small gestures and time together strengthen bonds.",
        "favourable": "Relationships are warm and supportive. Traditionally a good time for commitment, marriage talks or meeting someone new.",
        "mixed": "Relationships are generally fine but need care and clear communication. Small misunderstandings are easy to fix early.",
        "careful": "Relationships may feel strained. Be patient, avoid arguments over small things and do not rush big decisions.",
    },
    "health": {
        "steady": "Health is steady. A balanced routine keeps energy up; small habits make a difference.",
        "favourable": "Energy and vitality are traditionally good. A good time to start a fitness habit or healthy routine.",
        "mixed": "Health has ups and downs. Keep regular sleep, food and exercise, and do not ignore small complaints.",
        "careful": "Health needs extra care: watch stress, rest well and get check-ups on time. Avoid risky activities.",
    },
    "education": {
        "steady": "Studies go reasonably well. Regular revision pays off and new topics are easier to pick up.",
        "favourable": "Learning comes easily. Traditionally a good time for exams, courses, new skills and higher studies.",
        "mixed": "Studies need steady effort. Keep a regular study plan and avoid distractions.",
        "careful": "Concentration can suffer and results may need more effort. Plan early for exams and ask teachers for help.",
    },
    "family": {
        "steady": "Home life is pleasant and steady. Good for small family plans and get-togethers.",
        "favourable": "Home and family life are traditionally harmonious. A good time for family events, home improvement or property plans.",
        "mixed": "Family life has its ups and downs. Spend time together and handle household matters patiently.",
        "careful": "There may be tension or worries at home, or a family member may need support. Stay calm and listen.",
    },
}
DRIVER_TEXT = {
    "transit_good": "Slow-moving planets are supportive for this area now.",
    "transit_bad": "Slow-moving planets put this area under some pressure now.",
    "dasha_good": "Your current planetary period favours this area.",
    "dasha_bad": "Your current planetary period makes this area need extra care.",
    "saturn_cycle": "A long demanding Saturn phase (Sade Sati or Ashtama Shani) is running, which tradition links to tiredness and slower progress.",
}


def _level(score: float) -> str:
    return "favourable" if score >= 1.0 else "steady" if score >= 0.25 else "mixed" if score > -1.0 else "careful"


def _transit_points(area: dict, ref_sign: int, signs: dict[str, int]) -> tuple[float, list[str]]:
    pts, why = 0.0, []
    houses = area["houses"]
    for p, sign in signs.items():
        h = house_from(ref_sign, sign)
        aspected = {(h - 1 + n - 1) % 12 + 1 for n in ASPECTS[p]}
        if p == "jupiter":
            if h in houses:
                v = -0.5 if (area["key"] == "health" and h in (6, 8)) else 1.5
                pts += v
                why.append(f"Jupiter in house {h}")
            elif aspected & set(houses):
                pts += 1.0
                why.append(f"Jupiter aspects house {min(aspected & set(houses))}")
        elif p == "saturn":
            if h in houses:
                v = 1.0 if h in UPACHAYA else -1.5
                pts += v
                why.append(f"Saturn in house {h}")
            elif aspected & set(houses) and not (aspected & set(houses)) <= UPACHAYA:
                pts -= 0.5
                why.append(f"Saturn aspects house {min(aspected & set(houses))}")
        elif p in ("rahu", "ketu") and h in houses:
            v = 0.75 if h in UPACHAYA else (-1.0 if p == "rahu" else -0.5)
            pts += v
            why.append(f"{p.capitalize()} in house {h}")
    return pts, why


def _dasha_points(area: dict, chart: dict, md: str | None, ad: str | None, profiles: dict) -> tuple[float, list[str]]:
    pts, why = 0.0, []
    for lord, w in ((ad, 1.0), (md, 0.6)):
        if not lord:
            continue
        prof = profiles[lord]
        tied = set(prof["focus_houses"]) & set(area["houses"])
        karaka = lord in area["karakas"]
        if not tied and not karaka:
            continue
        lv = LEVEL_PT[prof["level"]]
        if area["key"] == "health" and tied & {6, 8} and not tied & {1}:
            lv = min(lv, -0.5)
        pts += lv * w * (1.0 if tied else 0.6)
        why.append(f"{'Antardasha' if w == 1.0 else 'Mahadasha'} lord {lord.capitalize()} ({prof['level']})")
    return pts, why


def area_outlook(chart: dict, iso: str, signs: dict[str, int], md: str | None, ad: str | None, profiles: dict,
                 saturn_cycle: bool) -> list[dict]:
    """Levels and texts for every life area at one moment."""
    moon = chart["rashi"]["sign"]
    refs = [moon] + ([chart["lagna"]["sign"]] if chart["lagna"]["reliable"] else [])
    out = []
    for area in AREAS:
        t_pts, t_why = 0.0, []
        for r in refs:
            p, w = _transit_points(area, r, signs)
            t_pts += p / len(refs)
            t_why += w
        d_pts, d_why = _dasha_points(area, chart, md, ad, profiles)
        s_pts = -1.5 if (saturn_cycle and area["key"] in ("health", "career")) else 0.0
        score = t_pts + d_pts + s_pts
        level = _level(score)
        drivers = []
        if s_pts:
            drivers.append(("saturn_cycle", abs(s_pts)))
        if t_pts:
            drivers.append(("transit_good" if t_pts > 0 else "transit_bad", abs(t_pts)))
        if d_pts:
            drivers.append(("dasha_good" if d_pts > 0 else "dasha_bad", abs(d_pts)))
        drivers.sort(key=lambda x: -x[1])
        # Mention the main driver that agrees with the level.
        lean = 1 if level == "favourable" else -1 if level in ("careful", "mixed") and score < -0.5 else 0
        note = next((DRIVER_TEXT[k] for k, _ in drivers if lean and ((k.endswith("good")) == (lean > 0))), "")
        text = TEXT[area["key"]][level] + (f" {note}" if note else "")
        out.append({"key": area["key"], "label": area["label"], "level": level, "score": round(score, 2), "text": text,
                    "why": (["Saturn cycle running"] if s_pts else []) + t_why + d_why})
    return out


def area_overview(timeline: list[dict], unit: str) -> list[dict]:
    """Whole-window view per area: average level, best and harder periods."""
    out = []
    for area in AREAS:
        rows = [(t["label"], next(a for a in t["areas"] if a["key"] == area["key"])) for t in timeline]
        avg = sum(a["score"] for _, a in rows) / max(len(rows), 1)
        level = _level(avg)
        best = [lab for lab, a in rows if a["level"] == "favourable"]
        hard = [lab for lab, a in rows if a["level"] == "careful"]
        parts = [TEXT[area["key"]][level]]
        if best:
            parts.append(f"Best {unit}: {', '.join(best[:4])}{' and more' if len(best) > 4 else ''}.")
        if hard:
            parts.append(f"Take more care in: {', '.join(hard[:4])}{' and more' if len(hard) > 4 else ''}.")
        out.append({"key": area["key"], "label": area["label"], "level": level, "score": round(avg, 2),
                    "text": " ".join(parts), "best": best, "careful": hard})
    return out
