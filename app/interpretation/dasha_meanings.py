"""Rule-based meanings for Vimshottari periods, built from the person's own chart.

For each period lord the text uses only calculated facts: the house it
occupies, the houses it rules, its dignity, retrogression/combustion and its
relationship with the Mahadasha lord. Every sentence names the factor it rests on.
"""

from __future__ import annotations

from ..engine.constants import PLANET_NAMES, SIGN_LORDS
from ..engine.dignity import natural_relationship
from .texts import DIGNITY_TEXT, DUSTHANA, HOUSE_THEMES, KENDRA, PLANET_THEMES, TRIKONA, UPACHAYA


def _pname(p: str) -> str:
    n = PLANET_NAMES.get(p)
    return n[0] if n else p.capitalize()


def _ord(n: int) -> str:
    return f"{n}{'st' if n == 1 else 'nd' if n == 2 else 'rd' if n == 3 else 'th'}"


def ruled_houses(chart: dict, planet: str) -> list[int]:
    if not chart["lagna"]["reliable"]:
        return []
    return [h["house"] for h in chart["houses"] if SIGN_LORDS[h["sign"]] == planet]


def lord_profile(chart: dict, planet: str) -> dict:
    pl = chart["planets"][planet]
    reliable = chart["lagna"]["reliable"]
    house = pl["house"] if reliable else None
    rules = ruled_houses(chart, planet)
    facts: list[str] = []
    tone = 0
    name = _pname(planet)

    facts.append(f"{name} signifies {PLANET_THEMES[planet]}.")
    if house:
        facts.append(f"In your chart it sits in house {house}, the house of {HOUSE_THEMES[house]}.")
        if house in KENDRA | TRIKONA:
            tone += 1
        elif house in DUSTHANA:
            tone -= 1
        if planet in ("saturn", "mars", "rahu", "ketu", "sun") and house in UPACHAYA:
            tone += 1
            facts.append("Natural malefics in upachaya houses (3, 6, 10, 11) are traditionally said to improve with time.")
    if rules:
        facts.append("It rules house " + " and ".join(str(r) for r in rules) + " (" + "; ".join(HOUSE_THEMES[r] for r in rules) + ").")
        if any(r in (5, 9) for r in rules):
            tone += 1
        if any(r in DUSTHANA for r in rules) and not any(r in TRIKONA for r in rules):
            tone -= 1
    d = pl.get("dignity")
    if d in DIGNITY_TEXT:
        facts.append(f"It {DIGNITY_TEXT[d]}.")
        tone += {"exalted": 2, "moolatrikona": 2, "own": 1, "friend": 0, "neutral": 0, "enemy": -1, "debilitated": -2}.get(d, 0)
    if pl.get("retrograde") and planet not in ("rahu", "ketu"):
        facts.append("It was retrograde at birth, traditionally read as results that come through review and repetition.")
    if pl.get("combust"):
        facts.append("It is combust (close to the Sun), traditionally weakening its independent results.")
        tone -= 1
    if planet in ("rahu", "ketu"):
        dispositor = SIGN_LORDS[pl["sign"]]
        facts.append(f"As a shadow planet it gives results through its sign lord {_pname(dispositor)}" +
                     (f", placed in house {chart['planets'][dispositor]['house']}." if reliable else "."))
    if not reliable:
        facts.append("Birth time is unknown, so house-based statements are left out.")
    level = "supportive" if tone >= 2 else "mixed" if tone >= 0 else "challenging"
    focus = sorted({h for h in ([house] if house else []) + rules})
    return {"planet": planet, "house": house, "rules": rules, "dignity": d, "level": level, "focus_houses": focus, "facts": facts}


def mahadasha_reading(chart: dict, md: dict) -> dict:
    prof = lord_profile(chart, md["lord"])
    name = _pname(md["lord"])
    themes = [HOUSE_THEMES[h] for h in prof["focus_houses"]]
    summary = (f"The {name} Mahadasha traditionally brings {PLANET_THEMES[md['lord']]} into focus"
               + (f", especially through {', '.join(themes)}." if themes else ".")
               + {"supportive": " Its placement factors are mostly supportive.",
                  "mixed": " Its placement factors are mixed.",
                  "challenging": " Several of its placement factors are traditionally considered difficult, so steady effort is advised."}[prof["level"]])
    return {"lord": md["lord"], "start": md["start"], "end": md["end"], "level": prof["level"], "summary": summary, "factors": prof["facts"],
            "focus_houses": prof["focus_houses"]}


def antardasha_reading(chart: dict, md_lord: str, ad: dict) -> dict:
    prof = lord_profile(chart, ad["lord"])
    rel = natural_relationship(ad["lord"], md_lord) if ad["lord"] != md_lord else "self"
    facts = list(prof["facts"])
    if rel in ("friend", "enemy", "neutral"):
        facts.append(f"{_pname(ad['lord'])} is a natural {rel} of {_pname(md_lord)}" +
                     {"friend": ", traditionally a cooperative combination.", "enemy": ", traditionally a combination with some friction.",
                      "neutral": "."}.get(rel, "."))
    if chart["lagna"]["reliable"] and prof["house"] and ad["lord"] != md_lord:
        md_house = chart["planets"][md_lord]["house"]
        dist = (prof["house"] - md_house) % 12 + 1
        if dist in (6, 8):
            facts.append(f"It is in the {_ord(dist)} house from the Mahadasha lord (a 6/8 relation), traditionally a sub-period of adjustments.")
        elif dist in (1, 5, 9, 4, 7, 10):
            facts.append(f"It is in the {_ord(dist)} house from the Mahadasha lord, traditionally a harmonious relation.")
    themes = [HOUSE_THEMES[h] for h in prof["focus_houses"]]
    summary = (f"{_pname(md_lord)}–{_pname(ad['lord'])}: traditionally colours this time with {PLANET_THEMES[ad['lord']]}"
               + (f", with attention on {', '.join(themes)}." if themes else "."))
    return {"lord": ad["lord"], "start": ad["start"], "end": ad["end"], "level": prof["level"], "relationship": rel,
            "summary": summary, "factors": facts}


def dasha_readings(chart: dict) -> dict:
    """Readings for the current Mahadasha, its Antardashas, and the next Mahadasha."""
    periods = chart["dasha"]["periods"]
    current = chart["dasha"]["current"]
    out = {"reliable": chart["dasha"]["reliable"], "current": None, "antardashas": [], "next": None}
    if not current:
        return out
    md_now = current[0]
    md_full = next((p for p in periods if p["start"] == md_now["start"]), None)
    out["current"] = mahadasha_reading(chart, md_now)
    if md_full:
        cur_ad_start = current[1]["start"] if len(current) > 1 else None
        for ad in md_full.get("children", []):
            r = antardasha_reading(chart, md_now["lord"], ad)
            r["current"] = ad["start"] == cur_ad_start
            out["antardashas"].append(r)
        idx = periods.index(md_full)
        if idx + 1 < len(periods):
            out["next"] = mahadasha_reading(chart, periods[idx + 1])
    return out
