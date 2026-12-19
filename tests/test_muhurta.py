"""Muhurta finder: every suggested window is re-checked against the Panchangam engine."""
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.engine.panchang import PanchangInput, compute_panchang
from app.main import app
from app.rules.muhurta import EVENTS, find_muhurtas

CHENNAI = (13.0827, 80.2707, "Asia/Kolkata")
DELHI = (28.6139, 77.2090, "Asia/Kolkata")
START = date(2027, 1, 10)


def _at(segments: list[dict], t: datetime) -> dict:
    for s in segments:
        if datetime.fromisoformat(s["start"]) <= t < datetime.fromisoformat(s["end"]):
            return s["value"]
    raise AssertionError(f"no segment at {t}")


def _check_window(event: str, day: dict, w: dict, place) -> None:
    rule = EVENTS[event]
    a, b = datetime.fromisoformat(w["start"]), datetime.fromisoformat(w["end"])
    assert b > a and w["minutes"] >= 20
    p = compute_panchang(PanchangInput(date.fromisoformat(day["date"]), *place))
    # sample the window every 5 minutes, away from the edges
    t = a + timedelta(minutes=1)
    while t < b - timedelta(minutes=1):
        tithi = _at(p["tithi"], t)
        assert tithi["name"] != "Amavasya"
        assert tithi["number_in_paksha"] not in (4, 9, 14) or tithi["name"] == "Purnima"
        tnum = 15 if tithi["name"] == "Purnima" else tithi["number_in_paksha"]
        assert tnum not in rule.extra_bad_tithis, (event, day["date"], tithi)
        n = _at(p["nakshatra"], t)
        assert n["index"] in rule.nakshatras, (day["date"], n)
        assert _at(p["karana"], t)["name"] != "Vishti"
        assert _at(p["yoga"], t)["name"] not in ("Vyatipata", "Vaidhriti")
        for key in ("rahu_kalam", "yamagandam", "gulika_kalam"):
            per = p["periods"][key]
            assert not (datetime.fromisoformat(per["start"]) <= t < datetime.fromisoformat(per["end"])), key
        for per in p["periods"]["dur_muhurta"]:
            assert not (datetime.fromisoformat(per["start"]) <= t < datetime.fromisoformat(per["end"]))
        if not rule.night:
            assert t <= datetime.fromisoformat(p["sunset"])
        t += timedelta(minutes=5)


@pytest.mark.parametrize("event", list(EVENTS))
def test_windows_pass_panchanga_checks(event):
    r = find_muhurtas(event, START, 45, *CHENNAI)
    assert r["dates"], event
    for day in r["dates"]:
        assert 1 <= len(day["windows"]) <= 3
        assert date.fromisoformat(day["date"]).weekday() not in EVENTS[event].avoid_weekdays
        for w in day["windows"]:
            assert w["level"] in ("excellent", "good", "fair") and 0 < w["score"] <= 100
            _check_window(event, day, w, CHENNAI)
    assert r["best"] == sorted(r["best"], key=lambda d: (-d["score"], d["date"]))


def test_marriage_season_closed_while_sun_in_dhanu():
    # Sun is in sidereal Dhanu from mid-December to mid-January.
    r = find_muhurtas("marriage", date(2026, 12, 20), 20, *DELHI)
    assert r["dates"] == [] and r["season_closed"]
    assert any("Dhanu" in s["reason"] for s in r["skipped"])


def test_griha_pravesha_only_in_its_months():
    r = find_muhurtas("griha_pravesha", START, 90, *CHENNAI)
    for day in r["dates"]:
        p = compute_panchang(PanchangInput(date.fromisoformat(day["date"]), *CHENNAI))
        assert p["lunar_month"]["amanta"] in ("Vaishakha", "Jyeshtha", "Magha", "Phalguna")
        assert not p["lunar_month"]["adhika"]


def test_personal_rules_remove_bad_taras_and_chandrashtama():
    natal_nak, natal_moon = 11, 5  # Uttara Phalguni, Kanya
    r = find_muhurtas("vehicle", START, 60, *CHENNAI, natal_nak=natal_nak, natal_moon=natal_moon)
    assert r["personal"] and r["dates"]
    from app.engine.constants import NAKSHATRAS
    for day in r["dates"]:
        for w in day["windows"]:
            for name in w["nakshatra"]:
                tara = ((NAKSHATRAS.index(name) - natal_nak) % 27 + 1) % 9 or 9
                assert tara not in (3, 5, 7)
    plain = find_muhurtas("vehicle", START, 60, *CHENNAI)
    assert len(r["dates"]) < len(plain["dates"])


def test_travel_disha_shoola():
    r = find_muhurtas("travel", START, 60, *CHENNAI, direction="east")
    assert all(date.fromisoformat(d["date"]).weekday() not in (0, 5) for d in r["dates"])
    assert r["direction"] == "east"


def test_api_muhurta():
    c = TestClient(app)
    body = {"event": "naming", "place": {"latitude": 13.08, "longitude": 80.27, "timezone": "Asia/Kolkata"},
            "start": "2027-01-10", "days": 30,
            "birth": {"birth_date": "1990-03-12", "birth_time": "06:45:00", "latitude": 12.97, "longitude": 77.59,
                      "timezone": "Asia/Kolkata"}}
    res = c.post("/api/v1/muhurta", json=body)
    assert res.status_code == 200, res.text
    j = res.json()
    assert j["personal"] and j["event_label"].startswith("Naming") and j["rules"] and j["note"] and j["disclaimer"]
    assert j["days_checked"] == 30 and j["end"] == "2027-02-08"
    assert c.post("/api/v1/muhurta", json={**body, "days": 200}).status_code == 422
    assert c.post("/api/v1/muhurta", json={**body, "event": "party"}).status_code == 422
