"""Phase 4: Panchangam against published Drik Panchang values, transits, readings, outlooks."""
from datetime import date, datetime, time, timezone

import pytest
from fastapi.testclient import TestClient

from app.engine.chart import BirthInput, compute_chart
from app.engine.panchang import PanchangInput, compute_panchang
from app.engine.transits import compute_transits, house_from
from app.interpretation.dasha_meanings import dasha_readings
from app.interpretation.predictions import tara
from app.main import app

DELHI = (28.6139, 77.2090, "Asia/Kolkata")
CHENNAI = (13.0827, 80.2707, "Asia/Kolkata")


def pan(d, place=DELHI):
    return compute_panchang(PanchangInput(d, *place))


def minutes(iso: str) -> int:
    t = datetime.fromisoformat(iso)
    return t.hour * 60 + t.minute


def near(iso: str, hhmm: str, tol: int = 3) -> bool:
    h, m = map(int, hhmm.split(":"))
    return abs(minutes(iso) - (h * 60 + m)) <= tol


def test_ugadi_2024_delhi():
    p = pan(date(2024, 4, 9))
    t = p["tithi"][0]
    assert t["value"]["name"] == "Pratipada" and t["value"]["paksha"] == "shukla"
    assert near(t["end"], "20:30")  # Drik: Pratipada ends 08:30 PM
    assert p["nakshatra"][0]["value"]["name"] == "Revati" and near(p["nakshatra"][0]["end"], "07:32")
    assert p["lunar_month"]["amanta"] == "Chaitra" and not p["lunar_month"]["adhika"]
    assert p["year"]["samvatsara"] == "Krodhi" and p["year"]["shaka"] == 1946
    assert near(p["sunrise"], "06:02", 2)
    assert p["karana"][0]["value"]["name"] == "Kimstughna"


def test_holi_purnima_2024():
    p = pan(date(2024, 3, 25))
    assert p["tithi"][0]["value"]["name"] == "Purnima" and near(p["tithi"][0]["end"], "12:29")
    assert p["year"]["samvatsara"] == "Shobhakrit"


def test_diwali_amavasya_2024():
    p = pan(date(2024, 11, 1))
    assert p["tithi"][0]["value"]["name"] == "Amavasya" and near(p["tithi"][0]["end"], "18:16")
    assert p["lunar_month"]["amanta"] == "Ashvina" and p["lunar_month"]["purnimanta"] == "Kartika"


def test_ugadi_2025_vishvavasu():
    p = pan(date(2025, 3, 30))
    assert p["tithi"][0]["value"]["name"] == "Pratipada" and near(p["tithi"][0]["end"], "12:49")
    assert p["year"]["samvatsara"] == "Vishvavasu"


def test_adhika_shravana_2023():
    p = pan(date(2023, 7, 20))
    assert p["lunar_month"]["amanta"] == "Shravana" and p["lunar_month"]["adhika"]


def test_thai_pongal_2024_chennai():
    p = pan(date(2024, 1, 15), CHENNAI)
    assert p["solar_month"]["tamil"] == "Thai" and p["solar_month"]["day"] == 1


def test_rahu_kalam_parts():
    # Monday = 2nd eighth of the day, Sunday = 8th (ends at sunset)
    mon = pan(date(2024, 3, 25))
    sr, ss = minutes(mon["sunrise"]), minutes(mon["sunset"])
    assert abs(minutes(mon["periods"]["rahu_kalam"]["start"]) - (sr + (ss - sr) / 8)) <= 1
    sun = pan(date(2025, 3, 30))
    assert minutes(sun["periods"]["rahu_kalam"]["end"]) == minutes(sun["sunset"])


def test_segments_are_contiguous():
    p = pan(date(2024, 1, 15), CHENNAI)
    for key in ("tithi", "nakshatra", "yoga", "karana"):
        segs = p[key]
        for a, b in zip(segs, segs[1:]):
            assert abs((datetime.fromisoformat(b["start"]) - datetime.fromisoformat(a["end"])).total_seconds()) < 2


def _chart(t=time(8, 15)):
    return compute_chart(BirthInput(birth_date=date(1992, 3, 10), birth_time=t, latitude=13.08, longitude=80.27, tz_name="Asia/Kolkata"))


def test_house_from():
    assert house_from(1, 1) == 1 and house_from(1, 0) == 12 and house_from(11, 0) == 2


def test_sade_sati_dates_for_taurus_moon():
    c = _chart()
    assert c["rashi"]["sign"] == 1  # Vrishabha
    tr = compute_transits(c, datetime(2026, 12, 18, tzinfo=timezone.utc), with_ingresses=False)
    s = tr["saturn"]
    assert s["saturn_house_from_moon"] == 11 and not s["sade_sati"]["active"]
    first = s["sade_sati"]["periods"][0]
    assert first["start"].startswith("2027-06")  # Saturn enters sidereal Aries in June 2027
    assert first["end"].startswith("2034")


def test_makar_sankranti_2027_ingress():
    c = _chart()
    tr = compute_transits(c, datetime(2026, 12, 18, tzinfo=timezone.utc), with_cycles=False)
    sun = next(i for i in tr["upcoming"] if i["planet"] == "sun" and i["sign"] == 9)
    assert sun["at"][:10] in ("2027-01-14", "2027-01-15")


def test_vedha_and_results_consistent():
    tr = compute_transits(_chart(), datetime(2026, 12, 18, tzinfo=timezone.utc), with_cycles=False, with_ingresses=False)
    for p, d in tr["planets"].items():
        assert d["result"] in ("favourable", "obstructed", "unfavourable")
        if d["vedha_by"]:
            assert d["result"] == "obstructed"


def test_tara():
    assert tara(5, 5) == "Janma" and tara(5, 6) == "Sampat" and tara(5, 14) == "Janma" and tara(26, 0) == "Sampat"


def test_readings_without_birth_time_skip_houses():
    r = dasha_readings(_chart(None))
    assert r["current"] and not r["reliable"]
    assert all("house" not in f or "unknown" in f for f in r["current"]["factors"][1:])


def test_readings_have_antardashas():
    r = dasha_readings(_chart())
    assert r["current"]["lord"] == "rahu" and len(r["antardashas"]) == 9
    assert sum(1 for a in r["antardashas"] if a["current"]) == 1


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


BIRTH = {"birth_date": "1992-03-10", "birth_time": "08:15:00", "latitude": 13.08, "longitude": 80.27, "timezone": "Asia/Kolkata"}


def test_endpoints(client):
    r = client.get("/api/v1/panchang", params={"latitude": 13.08, "longitude": 80.27, "timezone": "Asia/Kolkata", "on": "2024-04-09"})
    assert r.status_code == 200 and r.json()["tithi"][0]["value"]["name"] == "Pratipada"
    assert client.get("/api/v1/panchang", params={"latitude": 13.08, "longitude": 80.27, "timezone": "Nowhere/X"}).status_code == 422
    d = client.post("/api/v1/predictions/daily", json={"birth": BIRTH, "on": "2026-12-18"}).json()
    assert d["level"] in ("favourable", "mixed", "careful") and len(d["factors"]) >= 3 and "not scientifically" in d["disclaimer"]
    m = client.post("/api/v1/predictions/monthly", json={"birth": BIRTH, "year": 2026, "month": 12}).json()
    assert len(m["days"]) == 31 and len(m["sections"]) == 8
    t = client.post("/api/v1/transits", json={"birth": BIRTH}).json()
    assert set(t["planets"]) == {"sun", "moon", "mars", "mercury", "jupiter", "venus", "saturn", "rahu", "ketu"}
    assert client.post("/api/v1/dasha/readings", json={"birth": BIRTH}).status_code == 200


def test_long_range_outlooks(client):
    for years, n in ((1, 12), (5, 5), (10, 10)):
        body = {"birth": BIRTH, "years": years}
        if years == 1:
            body["year"] = 2027
        d = client.post("/api/v1/predictions/range", json=body).json()
        assert len(d["timeline"]) == n
        assert all(t["level"] in ("favourable", "mixed", "careful") and t["factors"] for t in d["timeline"])
        for p in ("jupiter", "saturn", "rahu", "ketu"):
            spans = [t for t in d["transits"] if t["planet"] == p]
            assert spans and all(a["to"] == b["from"] for a, b in zip(spans, spans[1:]))
        rahu = [t["sign"] for t in d["transits"] if t["planet"] == "rahu"]
        ketu = [t["sign"] for t in d["transits"] if t["planet"] == "ketu"]
        assert all((r + 6) % 12 == k for r, k in zip(rahu, ketu))
        assert "not scientifically" in d["disclaimer"]
    one = client.post("/api/v1/predictions/range", json={"birth": BIRTH, "years": 1, "year": 2027}).json()
    assert one["timeline"][0]["label"] == "January 2027" and one["start"] == "2027-01-01"
    assert any("Sade Sati" in s for s in one["summary"])  # starts June 2027 for this chart
    assert client.post("/api/v1/predictions/range", json={"birth": BIRTH, "years": 3}).status_code == 422
    nxt = client.post("/api/v1/predictions/range", json={"birth": BIRTH, "years": 1}).json()
    today = date.today()
    assert nxt["start"] == date(today.year, today.month, 1).isoformat() and len(nxt["timeline"]) == 12


def test_life_area_outlook():
    from app.interpretation.long_range import long_range_outlook
    chart = compute_chart(BirthInput(date(1990, 5, 15), time(10, 30), 12.97, 77.59, "Asia/Kolkata"))
    planets = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Rahu", "Ketu"]
    for years in (1, 5, 10):
        lr = long_range_outlook(chart, date(2027, 1, 1), years)
        assert [a["key"] for a in lr["areas"]] == ["career", "finance", "love", "health", "education", "family"]
        assert len(lr["timeline"]) == (12 if years == 1 else years)
        for t in lr["timeline"]:
            assert len(t["areas"]) == 6
            for a in t["areas"]:
                assert a["level"] in {"favourable", "steady", "mixed", "careful"}
                assert not any(p in a["text"] for p in planets), a["text"]  # readers see no planet lists
        assert not any(p in s for s in lr["summary"] for p in planets)
    # A Saturn cycle lowers health and work: Sade Sati for a Sagittarius Moon starts in late 2043.
    lr = long_range_outlook(chart, date(2047, 1, 1), 1)
    assert all(next(a for a in t["areas"] if a["key"] == "health")["level"] in ("mixed", "careful") for t in lr["timeline"])
