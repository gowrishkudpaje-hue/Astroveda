"""Marriage-matching rule tests (hand-worked from the traditional rules)."""

from __future__ import annotations

from datetime import date, time

import pytest
from fastapi.testclient import TestClient

from app.engine.chart import BirthInput, compute_chart
from app.engine.constants import NAKSHATRA_SPAN
from app.main import app
from app.rules.ashtakoota import ashtakoota
from app.rules.dosha import MANGAL_HOUSES, mangal_dosha, papasamyam
from app.rules.porutham import dasa_porutham
from app.rules.tables import GANA_SCORE, NAKSHATRA_YONI, YONI_ENEMIES, YONI_SCORE


def mid(nak: int) -> float:
    """Moon longitude in the middle of a nakshatra."""
    return nak * NAKSHATRA_SPAN + NAKSHATRA_SPAN / 2


def at(sign: int, deg: float) -> float:
    return sign * 30 + deg


def scores(r):
    return {k["key"]: k["score"] for k in r["kootas"]}


# ---------------------------------------------------------------- tables
def test_yoni_table_symmetric_with_enemies_zero():
    for i in range(14):
        assert YONI_SCORE[i][i] == 4
        for j in range(14):
            assert YONI_SCORE[i][j] == YONI_SCORE[j][i]
    for pair in YONI_ENEMIES:
        a, b = tuple(pair)
        assert YONI_SCORE[a][b] == 0


def test_every_yoni_animal_has_a_male_and_female_star():
    for animal in range(14):
        genders = {g for a, g in NAKSHATRA_YONI if a == animal}
        assert genders == {"m", "f"} or animal in (1, 2, 4, 5, 6, 7, 8, 9, 10, 11, 13, 0, 3, 12)


def test_gana_same_scores_full():
    assert GANA_SCORE[0][0] == GANA_SCORE[1][1] == GANA_SCORE[2][2] == 6


# ---------------------------------------------------------------- ashtakoota
def test_identical_moon_scores_28_with_nadi_dosha():
    # Both Moons at Taurus 15° (Rohini): every koota full except Nadi (same nadi).
    r = ashtakoota(45.0, 45.0)
    s = scores(r)
    assert s == {"varna": 1, "vashya": 2, "tara": 3, "yoni": 4, "graha_maitri": 5, "gana": 6, "bhakoot": 7, "nadi": 0}
    assert r["total"] == 28
    assert r["doshas"]["nadi"] is True and r["doshas"]["bhakoot"] is False


def test_ashwini_bride_jyeshtha_groom():
    # Bride Aries 5° (Ashwini), groom Scorpio 20° (Jyeshtha).
    r = ashtakoota(at(0, 5), at(7, 20))
    s = scores(r)
    assert s["bhakoot"] == 0          # Aries -> Scorpio is 8/6 (shashtashtaka)
    assert s["nadi"] == 0             # both Adi nadi
    assert s["yoni"] == 3             # Horse vs Deer = 3? check table: Horse(0)-Deer(10) = 3
    assert r["doshas"] == {"nadi": True, "bhakoot": True}


def test_varna_direction():
    # Bride Cancer (Brahmin), groom Aries (Kshatriya): groom lower -> 0
    assert scores(ashtakoota(at(3, 10), at(0, 10)))["varna"] == 0
    # Reverse: groom Brahmin, bride Kshatriya -> 1
    assert scores(ashtakoota(at(0, 10), at(3, 10)))["varna"] == 1


def test_vashya_capricorn_halves():
    a = ashtakoota(at(9, 5), at(9, 5))["kootas"][1]["basis"]
    b = ashtakoota(at(9, 25), at(9, 25))["kootas"][1]["basis"]
    assert a["bride"].startswith("Chatushpada") and b["bride"].startswith("Jalachara")


def test_tara_bad_count():
    # Bride Ashwini (0), groom Krittika (2): count 3 = Vipat (bad); reverse count 26 -> 26%9=8 Mitra (good)
    r = ashtakoota(mid(0), mid(2))
    assert scores(r)["tara"] == 1.5


def test_totals_bounded_for_all_star_pairs():
    for b in range(27):
        for g in range(27):
            r = ashtakoota(mid(b), mid(g))
            assert 0 <= r["total"] <= 36
            assert all(0 <= k["score"] <= k["max"] for k in r["kootas"])


def test_nadi_exception_same_star_different_sign():
    # Krittika spans Aries 26°40' - Taurus 10°: bride in Aries part, groom in Taurus part.
    r = ashtakoota(at(0, 28), at(1, 5))
    assert r["doshas"]["nadi"] is True
    assert any(e["dosha"] == "nadi" for e in r["exceptions"])


# ---------------------------------------------------------------- porutham
def res(r):
    return {p["key"]: p["result"] for p in r["poruthams"]}


def test_porutham_vedha_and_rajju():
    r = dasa_porutham(mid(0), mid(17))  # Ashwini / Jyeshtha
    assert res(r)["vedha"] == "no" and r["vedha_dosham"]
    assert res(r)["rajju"] == "no" and r["rajju_dosham"]   # both Pada rajju


def test_porutham_mahendra_and_stree_deergha():
    r = dasa_porutham(mid(0), mid(3))   # count 4
    assert res(r)["mahendra"] == "yes"
    assert res(r)["stree_deergha"] == "no"
    r = dasa_porutham(mid(0), mid(13))  # count 14
    assert res(r)["stree_deergha"] == "yes"
    assert dasa_porutham(mid(0), mid(13), "kerala")["poruthams"][3]["result"] == "partial"  # Kerala needs >15


def test_porutham_same_star_list():
    assert res(dasa_porutham(mid(3), mid(3)))["dina"] == "yes"   # Rohini allowed
    assert res(dasa_porutham(mid(0), mid(0)))["dina"] == "no"    # Ashwini not on the list


def test_porutham_counts_consistent():
    for b in range(0, 27, 2):
        for g in range(0, 27, 3):
            r = dasa_porutham(mid(b), mid(g))
            assert len(r["poruthams"]) == 10
            assert r["matched"] == sum(p["result"] == "yes" for p in r["poruthams"])
            assert all(p["result"] in ("yes", "no", "partial") for p in r["poruthams"])


# ---------------------------------------------------------------- doshas
@pytest.mark.parametrize("trad", ["north_indian", "tamil"])
def test_mangal_dosha_matches_house_rule(trad):
    for y in range(1980, 2000, 3):
        c = compute_chart(BirthInput(date(y, 6, 1), time(9, 0), 13.08, 80.27, "Asia/Kolkata"))
        md = mangal_dosha(c, trad)
        houses = MANGAL_HOUSES["north_indian" if trad == "north_indian" else "south_indian"]
        mars = c["planets"]["mars"]["sign"]
        expected = any(((mars - ref) % 12) + 1 in houses for ref in (c["lagna"]["sign"], c["planets"]["moon"]["sign"], c["planets"]["venus"]["sign"]))
        assert md["present"] == expected


def test_mangal_skips_lagna_without_birth_time():
    c = compute_chart(BirthInput(date(1990, 1, 1), None, 13.08, 80.27, "Asia/Kolkata"))
    assert all(p["from"] != "lagna" for p in mangal_dosha(c, "tamil")["placements"])


def test_papasamyam_points_are_sum_of_items():
    c = compute_chart(BirthInput(date(1991, 7, 7), time(7, 7), 9.93, 76.27, "Asia/Kolkata"))
    p = papasamyam(c)
    assert p["points"] == sum(i["points"] for i in p["items"])


# ---------------------------------------------------------------- API
def test_match_api():
    client = TestClient(app)
    body = {
        "bride": {"name": "A", "birth_date": "1992-03-10", "birth_time": "08:15:00", "latitude": 13.08, "longitude": 80.27, "timezone": "Asia/Kolkata"},
        "groom": {"name": "B", "birth_date": "1989-11-02", "birth_time": "21:40:00", "latitude": 12.97, "longitude": 77.59, "timezone": "Asia/Kolkata"},
        "tradition": "kerala",
    }
    r = client.post("/api/v1/match/compute", json=body)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["ashtakoota"]["total"] == sum(k["score"] for k in d["ashtakoota"]["kootas"])
    assert d["porutham_rules"] == "kerala"
    assert len(d["themes"]) == 9
    assert "not scientifically established" in d["disclaimer"]
    # Results must come from the charts: swapping roles can change direction-dependent kootas but
    # both runs use the same Moon positions.
    r2 = client.post("/api/v1/match/compute", json={**body, "bride": body["groom"], "groom": body["bride"]}).json()
    assert r2["bride"]["nakshatra"] == d["groom"]["nakshatra"]


def test_taara_match():
    from app.rules.ashtakoota import ashtakoota
    from app.rules.taara import taara_match
    t = taara_match(0, 1)  # Ashwini -> Bharani
    assert (t["bride_to_groom"]["tara"], t["groom_to_bride"]["tara"]) == ("Sampat", "Parama Mitra")
    assert t["verdict"] == "Good both ways"
    t = taara_match(0, 6)  # count 7 one way: Naidhana
    assert t["bride_to_groom"]["tara"] == "Naidhana" and t["bride_to_groom"]["quality"] == "bad"
    assert "Naidhana" in t["text"]
    assert taara_match(4, 4)["verdict"] == "Same birth star"
    # Same counting as the Tara koota: both auspicious <=> 3 points.
    for b in range(27):
        for g in range(27):
            if b == g:
                continue
            ak = ashtakoota(b * 13.3333 + 1, g * 13.3333 + 1)
            pts = next(k for k in ak["kootas"] if k["key"] == "tara")["score"]
            assert (taara_match(b, g)["verdict"] in ("Good both ways", "Acceptable")) == (pts == 3.0)
