"""Horoscope report as a PDF.

Everything printed here comes from the calculation engine and the fixed rule
texts; nothing is generated freely. The report is built in memory and
returned; nothing is stored.
"""

from __future__ import annotations

import io
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)
from xml.sax.saxutils import escape

from ..engine.constants import NAKSHATRAS, PLANETS, SIGNS
from ..engine.panchang import (YOGA_NAMES, _elongation, _karana_name, _tithi_info, _yoga_angle)
from ..engine.transits import compute_transits
from ..interpretation.dasha_meanings import dasha_readings
from ..interpretation.long_range import long_range_outlook
from ..interpretation.texts import DISCLAIMER
from ..rules.dosha import mangal_dosha

REPORT_VERSION = "1.0.0"

INK = colors.HexColor("#1B1440")
GOLD = colors.HexColor("#8A6A0C")
SAFFRON = colors.HexColor("#C2410C")
MUTED = colors.HexColor("#5B567A")
PAPER = colors.HexColor("#FFFDF6")
BAND = colors.HexColor("#F4EBD0")
LEVEL_COLOURS = {"favourable": colors.HexColor("#1F7A3A"), "careful": colors.HexColor("#B42318"),
                 "challenging": colors.HexColor("#B42318"), "mixed": colors.HexColor("#8A6A0C"),
                 "supportive": colors.HexColor("#1F7A3A"),
                 "unfavourable": colors.HexColor("#B42318"),
                 "steady": colors.HexColor("#2F6F8F")}

ABBR = {"sun": "Su", "moon": "Mo", "mars": "Ma", "mercury": "Me", "jupiter": "Ju",
        "venus": "Ve", "saturn": "Sa", "rahu": "Ra", "ketu": "Ke"}
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

# Characters outside the built-in PDF fonts' encoding are replaced.
_SAFE = str.maketrans({"\u2032": "'", "\u2033": '"', "\u2212": "-", "\u2192": "->", "\u2264": "<=", "\u2265": ">="})


def _t(s) -> str:
    text = str(s).translate(_SAFE)
    return escape(text.encode("cp1252", "replace").decode("cp1252"))


def _name(p: str) -> str:
    return p.capitalize()


def _d(iso: str | date | datetime, tz: ZoneInfo | None = None) -> str:
    if isinstance(iso, str):
        iso = datetime.fromisoformat(iso) if "T" in iso else date.fromisoformat(iso)
    if isinstance(iso, datetime):
        iso = (iso.astimezone(tz) if tz and iso.tzinfo else iso).date()
    return iso.strftime("%d %b %Y")


# --------------------------------------------------------------------------
# Charts (same geometry as the app, 400 x 400 box, scaled)
# --------------------------------------------------------------------------
N_HOUSES = [
    ([[200, 0], [300, 100], [200, 200], [100, 100]], (200, 92), (200, 182)),
    ([[0, 0], [200, 0], [100, 100]], (100, 34), (100, 88)),
    ([[0, 0], [100, 100], [0, 200]], (34, 100), (86, 104)),
    ([[0, 200], [100, 100], [200, 200], [100, 300]], (92, 200), (182, 204)),
    ([[0, 200], [100, 300], [0, 400]], (34, 300), (86, 304)),
    ([[0, 400], [100, 300], [200, 400]], (100, 368), (100, 318)),
    ([[200, 400], [100, 300], [200, 200], [300, 300]], (200, 308), (200, 222)),
    ([[200, 400], [300, 300], [400, 400]], (300, 368), (300, 318)),
    ([[400, 400], [300, 300], [400, 200]], (366, 300), (314, 304)),
    ([[400, 200], [300, 300], [200, 200], [300, 100]], (308, 200), (218, 204)),
    ([[400, 200], [300, 100], [400, 0]], (366, 100), (314, 104)),
    ([[400, 0], [300, 100], [200, 0]], (300, 34), (300, 88)),
]
S_CELLS = [(1, 0), (2, 0), (3, 0), (3, 1), (3, 2), (3, 3), (2, 3), (1, 3), (0, 3), (0, 2), (0, 1), (0, 0)]


def _bodies(chart: dict, div: str) -> tuple[int, dict[int, list[str]]]:
    v = chart["vargas"][div]
    by: dict[int, list[str]] = {}
    for p in PLANETS:
        retro = chart["planets"][p]["retrograde"] and p not in ("rahu", "ketu")
        by.setdefault(v["placements"][p], []).append(ABBR[p] + ("(R)" if retro else ""))
    return v["lagna_sign"], by


def chart_drawing(chart: dict, div: str, style: str, title: str, size: float = 80 * mm) -> Drawing:
    k = size / 400.0
    asc = ["Asc"] if chart["lagna"]["reliable"] else []
    d = Drawing(size, size + 14)
    Y = lambda y: size - y * k  # noqa: E731  (PDF y axis points up)
    d.add(Rect(0, 0, size, size, fillColor=PAPER, strokeColor=GOLD, strokeWidth=1.4))
    lagna, by = _bodies(chart, div)

    def items_at(x, y, items, fs, lh, colw, first_is_lagna):
        cols = 2 if len(items) > 4 else 1
        rows = -(-len(items) // cols)
        y0 = y - ((rows - 1) * lh) / 2 + 4
        for j, it in enumerate(items):
            c = (-1 if j % 2 == 0 else 1) if cols == 2 else 0
            r = j // 2 if cols == 2 else j
            colour = SAFFRON if (first_is_lagna and j == 0) else INK
            d.add(String(x * k + c * colw * k, Y(y0 + r * lh), it, fontName="Helvetica-Bold", fontSize=fs * k,
                         fillColor=colour, textAnchor="middle"))

    if style == "north":
        d.add(Line(0, size, size, 0, strokeColor=GOLD, strokeWidth=0.8))
        d.add(Line(0, 0, size, size, strokeColor=GOLD, strokeWidth=0.8))
        d.add(Polygon([size / 2, size, size, size / 2, size / 2, 0, 0, size / 2], fillColor=None,
                      strokeColor=GOLD, strokeWidth=0.8))
        for i, (poly, centre, num) in enumerate(N_HOUSES):
            sign = (lagna + i) % 12
            tri = len(poly) == 3
            d.add(String(num[0] * k, Y(num[1]), str(sign + 1), fontName="Helvetica", fontSize=11 * k, fillColor=MUTED,
                         textAnchor="middle"))
            items = (asc if i == 0 else []) + by.get(sign, [])
            items_at(centre[0], centre[1], items, 12.5 if tri else 14, 15 if tri else 17, 22 if tri else 28, i == 0 and bool(asc))
    else:
        for sign, (col, row) in enumerate(S_CELLS):
            x, y = col * 100, row * 100
            d.add(Rect(x * k, Y(y + 100), 100 * k, 100 * k, fillColor=None, strokeColor=GOLD, strokeWidth=0.7))
            if sign == lagna and asc:
                d.add(Line(x * k, Y(y + 22), (x + 22) * k, Y(y), strokeColor=SAFFRON, strokeWidth=1.4))
            d.add(String((x + 95) * k, Y(y + 14), SIGNS[sign], fontName="Helvetica", fontSize=10 * k, fillColor=MUTED,
                         textAnchor="end"))
            items = (asc if sign == lagna else []) + by.get(sign, [])
            items_at(x + 50, y + 56, items, 13.5, 16, 22, sign == lagna and bool(asc))
        d.add(Rect(100 * k, Y(300), 200 * k, 200 * k, fillColor=PAPER, strokeColor=GOLD, strokeWidth=0.7))
        d.add(String(200 * k, Y(198), title, fontName="Helvetica-Bold", fontSize=17 * k, fillColor=GOLD, textAnchor="middle"))
    if style == "north":
        d.add(String(size / 2, size + 4, title, fontName="Helvetica-Bold", fontSize=10, fillColor=GOLD, textAnchor="middle"))
    return d


# --------------------------------------------------------------------------
# Building blocks
# --------------------------------------------------------------------------
def _styles():
    ss = getSampleStyleSheet()
    base = ParagraphStyle("b", parent=ss["BodyText"], fontName="Helvetica", fontSize=9.5, leading=13, textColor=INK)
    return {
        "title": ParagraphStyle("t", parent=base, fontName="Helvetica-Bold", fontSize=22, leading=27, textColor=GOLD,
                                alignment=TA_CENTER),
        "sub": ParagraphStyle("s", parent=base, fontSize=11, leading=15, alignment=TA_CENTER, textColor=MUTED),
        "h1": ParagraphStyle("h1", parent=base, fontName="Helvetica-Bold", fontSize=14, leading=18, textColor=GOLD,
                             spaceBefore=10, spaceAfter=6),
        "h2": ParagraphStyle("h2", parent=base, fontName="Helvetica-Bold", fontSize=11, leading=14, spaceBefore=6,
                             spaceAfter=3),
        "body": base,
        "small": ParagraphStyle("sm", parent=base, fontSize=8, leading=10.5, textColor=MUTED),
        "cell": ParagraphStyle("c", parent=base, fontSize=8.5, leading=11),
        "note": ParagraphStyle("n", parent=base, fontSize=9, leading=12, textColor=SAFFRON),
    }


def _table(rows: list[list], widths: list[float], st: dict, header: bool = True) -> Table:
    data = [[c if isinstance(c, Paragraph) else Paragraph(_t(c), st["cell"]) for c in r] for r in rows]
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    cmds = [("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D9CCA3")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5)]
    if header:
        cmds += [("BACKGROUND", (0, 0), (-1, 0), BAND), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold")]
    t.setStyle(TableStyle(cmds))
    return t


def _level(level: str, st: dict) -> Paragraph:
    c = LEVEL_COLOURS.get(level, INK)
    return Paragraph(f'<font color="{c.hexval().replace("0x", "#")}"><b>{_t(level.capitalize())}</b></font>', st["cell"])


def _birth_panchang(chart: dict) -> dict:
    jd = chart["time"]["julian_day_ut"]
    ay = chart["settings"]["ayanamsa"]
    el = _elongation(jd, ay)
    ti = _tithi_info(el)
    yoga = YOGA_NAMES[int(_yoga_angle(jd, ay) // (360 / 27)) % 27]
    return {"tithi": f"{'Shukla' if ti['paksha'] == 'shukla' else 'Krishna'} {ti['name']}", "yoga": yoga,
            "karana": _karana_name(el)}


# --------------------------------------------------------------------------
# The report
# --------------------------------------------------------------------------
def build_horoscope_pdf(chart: dict, *, name: str, place_name: str, style: str = "north", tradition: str = "north_indian",
                        now: datetime | None = None, tz_name: str | None = None, years_outlook: tuple[int, ...] = (1, 5)) -> bytes:
    now = now or datetime.now(timezone.utc)
    tz = ZoneInfo(tz_name or chart["time"].get("tz_name") or "UTC")
    today = now.astimezone(tz).date()
    st = _styles()
    ay, node = chart["settings"]["ayanamsa"], chart["settings"]["node"]
    reliable = chart["lagna"]["reliable"]
    out: list = []

    # ---- Cover / birth details ------------------------------------------
    t = chart["time"]
    local_birth = datetime.fromisoformat(t["utc"]).astimezone(ZoneInfo(t["tz_name"])) if t.get("tz_name") else \
        datetime.fromisoformat(t["utc"])
    out += [Spacer(1, 6 * mm), Paragraph("AstroVeda Horoscope Report", st["title"]), Spacer(1, 2 * mm),
            Paragraph(_t(name), ParagraphStyle("nm", parent=st["sub"], fontName="Helvetica-Bold", fontSize=15,
                                                leading=19, textColor=INK)),
            Paragraph(_t(f"Born {local_birth.strftime('%A, %d %B %Y')}"
                         + (f" at {local_birth.strftime('%H:%M')}" if reliable else " (birth time not known)")
                         + f" in {place_name}"), st["sub"]),
            Spacer(1, 5 * mm)]

    if not reliable:
        unc = chart.get("uncertainty", {})
        msg = ("The birth time is not known, so noon was used. The Lagna (ascendant), houses, divisional charts and "
               "dasha dates are not reliable and are left out or marked.")
        if unc.get("moon_sign_certain") is False:
            a, b = SIGNS[unc["day_start"]["moon_sign"]], SIGNS[unc["day_end"]["moon_sign"]]
            msg += f" The Moon changed sign that day ({a} to {b}), so the Moon sign and every Moon-based result may differ."
        elif unc.get("nakshatra_certain") is False:
            a, b = NAKSHATRAS[unc["day_start"]["nakshatra"]], NAKSHATRAS[unc["day_end"]["nakshatra"]]
            msg += f" The Moon changed nakshatra that day ({a} to {b}), so the birth star may differ."
        out.append(Paragraph(_t(msg), st["note"]))
    elif chart.get("uncertainty", {}).get("minutes"):
        out.append(Paragraph(_t(f"Birth time uncertainty: ±{chart['uncertainty']['minutes']} minutes. Divisional charts "
                                "whose Lagna could change are flagged in the app."), st["note"]))

    pan = _birth_panchang(chart)
    nk = chart["janma_nakshatra"]
    facts = [
        ["Detail", "Value"],
        ["Date and time", local_birth.strftime("%d %b %Y, %H:%M") + (f" ({t['tz_name']}, UTC{t['offset_hours']:+g})" if t.get("tz_name") else "")
         if reliable else local_birth.strftime("%d %b %Y") + " (time unknown)"],
        ["Place", f"{place_name} ({chart['location']['latitude']:.2f}, {chart['location']['longitude']:.2f})"],
        ["Weekday (vara)", WEEKDAYS[local_birth.weekday()]],
        ["Lagna (ascendant)", f"{chart['lagna']['sign_name']} ({chart['lagna']['sign_sanskrit']}) {chart['lagna']['dms']}"
         if reliable else "Not available without birth time"],
        ["Moon sign (rashi)", f"{chart['rashi']['sign_name']} ({chart['rashi']['sign_sanskrit']})"],
        ["Birth star (nakshatra)", f"{nk['name']}, pada {nk['pada']} (lord {_name(nk['lord'])})"],
        ["Tithi / Yoga / Karana", f"{pan['tithi']} / {pan['yoga']} / {pan['karana']}"],
        ["Ayanamsa", f"{chart['settings']['ayanamsa'].replace('_', ' ').title()} {chart['settings']['ayanamsa_dms']}, "
                     f"{chart['settings']['node']} node, whole-sign houses"],
    ]
    out.append(_table(facts, [45 * mm, 125 * mm], st))
    out.append(Spacer(1, 6 * mm))

    # ---- Charts ------------------------------------------------------------
    charts = Table([[chart_drawing(chart, "D1", style, "Rashi (D1)"), chart_drawing(chart, "D9", style, "Navamsa (D9)")]],
                   colWidths=[87 * mm, 87 * mm])
    charts.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER")]))
    out.append(KeepTogether([Paragraph("Birth charts", st["h1"]), charts,
                             Paragraph(("North Indian style: houses are fixed, house 1 at the top; the small numbers are "
                                        "sign numbers (1 = Aries)." if style == "north" else
                                        "South Indian style: signs are fixed, Pisces at top left; the diagonal marks the Lagna.")
                                       + " (R) = retrograde. Asc = Lagna."
                                       + ("" if reliable else " Without a birth time the Lagna is not shown and the "
                                          "Navamsa is only indicative."), st["small"])]))

    # ---- Planets -----------------------------------------------------------
    out.append(PageBreak())
    out.append(Paragraph("Planetary positions", st["h1"]))
    rows = [["Planet", "Sign", "Degree", "Nakshatra (pada)", "House", "Dignity", "Notes"]]
    for p in PLANETS:
        pl = chart["planets"][p]
        notes = ", ".join(x for x in ["Retrograde" if pl["retrograde"] and p not in ("rahu", "ketu") else "",
                                      "Combust" if pl.get("combust") else ""] if x)
        rows.append([f"{pl['name']} ({pl['sanskrit']})", pl["sign_name"], pl["dms"],
                     f"{pl['nakshatra']['name']} ({pl['nakshatra']['pada']})", str(pl["house"]) if reliable else "-",
                     (pl.get("dignity") or "-").replace("_", " "), notes])
    out.append(_table(rows, [30 * mm, 23 * mm, 18 * mm, 35 * mm, 13 * mm, 22 * mm, 29 * mm], st))

    if reliable:
        out.append(Paragraph("Houses", st["h1"]))
        rows = [["House", "Sign", "Lord", "Lord placed in", "Occupants"]]
        for h in chart["houses"]:
            rows.append([str(h["house"]), h["sign_name"], _name(h["lord"]), f"House {h['lord_house']}",
                         ", ".join(_name(o) for o in h["occupants"]) or "-"])
        out.append(_table(rows, [15 * mm, 28 * mm, 25 * mm, 30 * mm, 72 * mm], st))

    # ---- Mangal dosha -------------------------------------------------------
    md = mangal_dosha(chart, tradition)
    out.append(Paragraph("Mangal dosha (Kuja dosha)", st["h1"]))
    if not md["present"]:
        txt = "Not present by the rule used: Mars is not in the listed houses from the Lagna, Moon or Venus."
    else:
        where = "; ".join(f"house {f['house']} from {'the Lagna' if f['from'] == 'lagna' else 'the Moon' if f['from'] == 'moon' else 'Venus'}" for f in md["placements"])
        txt = f"Present: Mars is in {where}."
        if md["cancelled"]:
            txt += " Traditional cancellations apply: " + " ".join(md["cancellations"])
    out += [Paragraph(_t(txt), st["body"]), Paragraph(_t(md["note"]), st["small"])]

    # ---- Dasha -------------------------------------------------------------
    out.append(PageBreak())
    out.append(Paragraph("Vimshottari dasha", st["h1"]))
    if not chart["dasha"].get("reliable", True):
        out.append(Paragraph("The dasha start depends on the Moon's exact position, which is uncertain for this birth "
                             "time, so period dates may be shifted.", st["note"]))
    rows = [["Mahadasha", "From", "To", ""]]
    cur_md = chart["dasha"]["current"][0]["start"] if chart["dasha"].get("current") else None
    for p in chart["dasha"]["periods"]:
        rows.append([_name(p["lord"]), _d(p["start"], tz), _d(p["end"], tz), "Running now" if p["start"] == cur_md else ""])
    out.append(_table(rows, [35 * mm, 35 * mm, 35 * mm, 35 * mm], st))

    rd = dasha_readings(chart)
    if rd["current"]:
        c = rd["current"]
        out += [Paragraph(_t(f"Current Mahadasha: {_name(c['lord'])} ({_d(c['start'], tz)} to {_d(c['end'], tz)})"), st["h2"]),
                Paragraph(_t(c["summary"]), st["body"])]
        out += [Paragraph(_t("• " + f), st["small"]) for f in c["factors"]]
        rows = [["Antardasha", "From", "To", "Tone", "Reading"]]
        for a in rd["antardashas"]:
            if a["end"][:10] < (today.replace(year=today.year - 1)).isoformat():
                continue
            rows.append([_name(a["lord"]) + (" (now)" if a["current"] else ""), _d(a["start"], tz), _d(a["end"], tz),
                         _level(a["level"], st), a["summary"]])
        out.append(Paragraph("Sub-periods (Antardasha)", st["h2"]))
        out.append(_table(rows, [24 * mm, 22 * mm, 22 * mm, 20 * mm, 82 * mm], st))
        if rd["next"]:
            n = rd["next"]
            out += [Paragraph(_t(f"Next Mahadasha: {_name(n['lord'])} from {_d(n['start'], tz)}"), st["h2"]),
                    Paragraph(_t(n["summary"]), st["body"])]

    # ---- Transits -----------------------------------------------------------
    out.append(PageBreak())
    tr = compute_transits(chart, now, ay, node)
    out.append(Paragraph(_t(f"Planets now (Gochara) - {today.strftime('%d %b %Y')}"), st["h1"]))
    rows = [["Planet", "Now in", "House from Moon", "Traditional result"]]
    for p in PLANETS:
        x = tr["planets"][p]
        res = x["result"] + (f" (blocked by {', '.join(_name(v) for v in x['vedha_by'])})" if x.get("vedha_by") else "")
        rows.append([_name(p) + (" (R)" if x["retrograde"] and p not in ("rahu", "ketu") else ""), x["sign_name"],
                     str(x["house_from_moon"]), _level(x["result"], st) if not x.get("vedha_by") else res])
    out.append(_table(rows, [30 * mm, 35 * mm, 32 * mm, 73 * mm], st))
    sat = tr["saturn"]
    ss = sat["sade_sati"]
    if ss["active"]:
        p = next(x for x in ss["periods"] if x["active"])
        sat_txt = f"Sade Sati is running now ({_d(p['start'])} to {_d(p['end'])})."
    else:
        nxt = next((x for x in ss["periods"] if x["start"] > today.isoformat()), None)
        sat_txt = "Sade Sati is not running now." + (f" The next one is expected from {_d(nxt['start'])} to {_d(nxt['end'])}." if nxt else "")
    if sat["ashtama_shani"]["active"]:
        sat_txt += " Ashtama Shani (Saturn 8th from the Moon) is running."
    out += [Paragraph("Saturn cycles", st["h2"]), Paragraph(_t(sat_txt), st["body"])]

    # ---- Outlooks -------------------------------------------------------------
    lr = None
    for yrs in years_outlook:
        start = date(today.year, today.month, 1) if yrs == 1 else today
        lr = long_range_outlook(chart, start, yrs, ay, node)
        head = "Next 12 months" if yrs == 1 else f"Next {yrs} years ({_d(lr['start'])} to {_d(lr['end'])})"
        block = [Paragraph(_t(head), st["h1"])]
        block += [Paragraph(_t("• " + x), st["body"]) for x in lr["summary"]]
        rows = [["Life area", "Outlook", "What it means"]]
        for a in lr["areas"]:
            rows.append([Paragraph(f"<b>{_t(a['label'])}</b>", st["cell"]), _level(a["level"], st), a["text"]])
        block.append(Spacer(1, 2 * mm))
        block.append(_table(rows, [34 * mm, 22 * mm, 114 * mm], st))
        unit = "Month" if yrs == 1 else "Year"
        keys = [a["key"] for a in lr["areas"]]
        short = {"career": "Work", "finance": "Money", "love": "Love", "health": "Health", "education": "Study", "family": "Family"}
        grid = [[unit] + [short[k] for k in keys]]
        for row in lr["timeline"]:
            by = {a["key"]: a for a in row["areas"]}
            grid.append([row["label"]] + [_level(by[k]["level"], st) for k in keys])
        out.append(KeepTogether(block))
        out.append(KeepTogether([Spacer(1, 3 * mm), Paragraph(_t(f"{unit} by {unit.lower()}"), st["h2"]),
                                 _table(grid, [38 * mm] + [22 * mm] * len(keys), st)]))
    if lr:
        out.append(Paragraph(_t("How the levels are worked out: " + lr["method"]), st["small"]))

    # ---- About ---------------------------------------------------------------
    out += [Spacer(1, 6 * mm), Paragraph("About this report", st["h1"]),
            Paragraph(_t("Positions are calculated with the Swiss Ephemeris using the sidereal zodiac and the settings "
                         "shown on the first page. Readings are traditional associations chosen by fixed rules from "
                         "those positions; they are not written by an AI and contain no invented figures."), st["body"]),
            Spacer(1, 2 * mm), Paragraph(_t(DISCLAIMER), st["body"])]

    buf = io.BytesIO()
    gen = now.astimezone(tz).strftime("%d %b %Y %H:%M")

    def _page(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawString(15 * mm, 10 * mm, _t_plain(f"AstroVeda report for {name} - generated {gen}"))
        canvas.drawRightString(A4[0] - 15 * mm, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=14 * mm,
                            bottomMargin=16 * mm, title=f"AstroVeda report - {_t_plain(name)}", author="AstroVeda",
                            subject="Vedic horoscope report", creator=f"AstroVeda report {REPORT_VERSION}")
    doc.build(out, onFirstPage=_page, onLaterPages=_page)
    return buf.getvalue()


def _t_plain(s: str) -> str:
    return str(s).translate(_SAFE).encode("cp1252", "replace").decode("cp1252")
