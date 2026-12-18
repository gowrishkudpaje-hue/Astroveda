"""Phase 7: PDF horoscope report."""
import base64
import re
import zlib
from datetime import date, datetime, time, timezone

from fastapi.testclient import TestClient

from app.engine.chart import BirthInput, compute_chart
from app.main import app
from app.reports.horoscope_pdf import build_horoscope_pdf

client = TestClient(app)
BIRTH = {"birth_date": "1990-05-15", "birth_time": "10:30", "latitude": 12.97, "longitude": 77.59, "timezone": "Asia/Kolkata"}


def pdf_text(pdf: bytes) -> str:
    """Concatenate the text of all compressed content streams."""
    out = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\n?endstream", pdf, re.S):
        data = m.group(1).strip()
        if data.endswith(b"~>"):  # ASCII85 wrapper
            data = base64.a85decode(data, adobe=True)
        try:
            data = zlib.decompress(data)
        except zlib.error:
            pass
        out.append(data.decode("cp1252", "replace"))
    text = "\n".join(out)
    text = re.sub(r"\\([0-7]{3})", lambda m: bytes([int(m.group(1), 8)]).decode("cp1252", "replace"), text)
    return text.replace("\\(", "(").replace("\\)", ")")


def test_report_endpoint_returns_pdf():
    r = client.post("/api/v1/reports/horoscope", json={"birth": BIRTH, "name": "Asha Rao", "place_name": "Bengaluru, India"})
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert 'filename="AstroVeda-Asha-Rao.pdf"' in r.headers["content-disposition"]
    assert r.content.startswith(b"%PDF")
    txt = pdf_text(r.content)
    for s in ["AstroVeda Horoscope Report", "Asha Rao", "Cancer (Karka)", "Uttara Ashadha, pada 1", "Vimshottari dasha",
              "Mangal dosha", "Next 12 months", "Next 5 years", "Work & career", "Love & marriage", "scientifically"]:
        assert s in txt, s


def test_report_contents_match_engine():
    chart = compute_chart(BirthInput(date(1990, 5, 15), time(10, 30), 12.97, 77.59, "Asia/Kolkata"))
    txt = pdf_text(build_horoscope_pdf(chart, name="X", place_name="Bengaluru", now=datetime(2026, 12, 18, tzinfo=timezone.utc)))
    for p in chart["planets"].values():
        assert p["dms"].replace('"', "") .split("'")[0] in txt  # degree and minute of each planet
    assert "Running now" in txt and "Rahu" in txt
    assert "AI" in txt  # "not written by an AI" statement


def test_report_unknown_birth_time_and_south_style():
    r = client.post("/api/v1/reports/horoscope", json={
        "birth": {k: v for k, v in BIRTH.items() if k != "birth_time"}, "name": "No Time", "chart_style": "south",
        "tradition": "tamil"})
    assert r.status_code == 200
    txt = pdf_text(r.content)
    assert "birth time not known" in txt
    assert "The Moon changed sign that day" in txt
    assert "Not available without birth time" in txt
    assert "Houses" not in txt.split("Mangal dosha")[0].split("Planetary positions")[1]


def test_report_validation():
    assert client.post("/api/v1/reports/horoscope", json={"birth": BIRTH, "name": ""}).status_code == 422
    bad = dict(BIRTH, timezone="Mars/Olympus")
    assert client.post("/api/v1/reports/horoscope", json={"birth": bad, "name": "A"}).status_code == 422
