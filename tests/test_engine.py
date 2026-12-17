"""Calculation verification tests.

References used:
* Drik Panchang published Sankranti moments (Lahiri). These pin the Sun's
  sidereal longitude, i.e. ephemeris + ayanamsa together.
* Mahatma Gandhi's widely published chart (2 Oct 1869, ~07:12 LMT, Porbandar):
  Libra lagna; Moon in Cancer (Ashlesha); Sun Virgo; Mars, Mercury, Venus in
  Libra; Jupiter retrograde in Aries; Saturn Scorpio; Rahu Cancer; Ketu Capricorn;
  born in Mercury dasha.
* Hand-worked divisional chart examples from the BPHS rules.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

import pytest

from app.engine import ephemeris
from app.engine.chart import BirthInput, compute_chart, nakshatra_info
from app.engine.dasha import current_periods, vimshottari
from app.engine.divisional import varga_sign
from app.engine.timeconv import resolve_birth_time

IST = timezone(timedelta(hours=5, minutes=30))


def _sun(dt: datetime, ayanamsa: str) -> float:
    return ephemeris.sidereal_positions(ephemeris.julian_day_ut(dt), ayanamsa)[0]["sun"].longitude


def _ingress(target: float, start: datetime, end: datetime, ayanamsa: str) -> datetime:
    a, b = start, end
    for _ in range(50):
        m = a + (b - a) / 2
        if ((_sun(m, ayanamsa) - target + 540) % 360) - 180 < 0:
            a = m
        else:
            b = m
    return a


SANKRANTIS = [
    # (target longitude, published Drik Panchang moment IST)
    (270.0, datetime(2025, 1, 14, 9, 3, tzinfo=IST)),   # Makara Sankranti 2025
    (0.0, datetime(2025, 4, 14, 3, 30, tzinfo=IST)),    # Mesha Sankranti 2025
    (270.0, datetime(2024, 1, 15, 2, 54, tzinfo=IST)),  # Makara Sankranti 2024
]


@pytest.mark.parametrize("target,published", SANKRANTIS)
def test_sankranti_lahiri_vp285_matches_drik(target, published):
    found = _ingress(target, published - timedelta(days=1), published + timedelta(days=1), "lahiri_vp285")
    assert abs((found - published).total_seconds()) < 3 * 60


@pytest.mark.parametrize("target,published", SANKRANTIS)
def test_sankranti_lahiri_standard_within_12_minutes(target, published):
    # Standard Swiss Ephemeris Lahiri differs from Drik's variant by ~25".
    found = _ingress(target, published - timedelta(days=1), published + timedelta(days=1), "lahiri")
    assert abs((found - published).total_seconds()) < 12 * 60


def test_lahiri_ayanamsa_j2000():
    _, ayan = ephemeris.sidereal_positions(ephemeris.julian_day_ut(datetime(2000, 1, 1, 12, tzinfo=timezone.utc)))
    assert ayan == pytest.approx(23.853, abs=0.002)  # 23°51'


def test_ephemeris_files_in_use_and_agree_with_moshier():
    assert ephemeris.ephemeris_source() == "swiss_ephemeris_files"
    import swisseph as swe
    jd = ephemeris.julian_day_ut(datetime(1990, 6, 15, 6, tzinfo=timezone.utc))
    for pid in (swe.SUN, swe.MOON, swe.MARS, swe.SATURN):
        a = swe.calc_ut(jd, pid, swe.FLG_SWIEPH)[0][0]
        b = swe.calc_ut(jd, pid, swe.FLG_MOSEPH)[0][0]
        assert abs(a - b) < 0.001  # < 3.6 arc-seconds


def test_gandhi_reference_chart():
    c = compute_chart(BirthInput(date(1869, 10, 2), time(7, 12), 21.6417, 69.6293, None, time_basis="lmt"))
    signs = {k: v["sign_name"] for k, v in c["planets"].items()}
    assert c["lagna"]["sign_name"] == "Libra"
    assert signs == {
        "sun": "Virgo", "moon": "Cancer", "mars": "Libra", "mercury": "Libra", "jupiter": "Aries",
        "venus": "Libra", "saturn": "Scorpio", "rahu": "Cancer", "ketu": "Capricorn",
    }
    assert c["planets"]["jupiter"]["retrograde"] is True
    assert c["janma_nakshatra"]["name"] == "Ashlesha"
    assert c["dasha"]["starting_lord"] == "mercury"
    assert c["planets"]["moon"]["house"] == 10
    assert c["planets"]["sun"]["house"] == 12


def test_ketu_opposite_rahu_and_nodes_retrograde():
    c = compute_chart(BirthInput(date(1995, 3, 21), time(10, 0), 13.08, 80.27, "Asia/Kolkata"))
    r, k = c["planets"]["rahu"], c["planets"]["ketu"]
    assert (k["longitude"] - r["longitude"]) % 360 == pytest.approx(180)
    assert r["retrograde"] and k["retrograde"]


def test_houses_are_whole_sign_from_lagna():
    c = compute_chart(BirthInput(date(1988, 8, 8), time(18, 30), 12.97, 77.59, "Asia/Kolkata"))
    lagna = c["lagna"]["sign"]
    for p in c["planets"].values():
        assert p["house"] == ((p["sign"] - lagna) % 12) + 1
    assert c["houses"][0]["sign"] == lagna


# ------------------------------------------------------------------ divisional
def lon(sign: int, deg: float) -> float:
    return sign * 30 + deg


@pytest.mark.parametrize("longitude,expected", [
    (lon(0, 1), 0), (lon(0, 29), 8),           # Aries: Aries..Sagittarius
    (lon(1, 1), 9), (lon(1, 5), 10),           # Taurus starts Capricorn
    (lon(2, 1), 6), (lon(3, 1), 3),            # Gemini->Libra, Cancer->Cancer
    (lon(11, 29.9), 11),                       # last navamsa of Pisces = Pisces
])
def test_navamsa(longitude, expected):
    assert varga_sign(longitude, 9) == expected


def test_navamsa_equals_continuous_count():
    for i in range(3600):
        L = i * 0.1 + 0.01
        assert varga_sign(L, 9) == int(L / (10 / 3)) % 12


@pytest.mark.parametrize("longitude,expected", [
    (lon(0, 10), 4), (lon(0, 20), 3), (lon(1, 10), 3), (lon(1, 20), 4),
])
def test_hora(longitude, expected):
    assert varga_sign(longitude, 2) == expected


@pytest.mark.parametrize("longitude,expected", [
    (lon(0, 5), 0), (lon(0, 15), 4), (lon(0, 25), 8), (lon(9, 25), 5),
])
def test_drekkana(longitude, expected):
    assert varga_sign(longitude, 3) == expected


def test_saptamsa_and_dashamsa_even_sign_offsets():
    assert varga_sign(lon(1, 1), 7) == 7      # Taurus starts from Scorpio
    assert varga_sign(lon(0, 1), 7) == 0
    assert varga_sign(lon(1, 1), 10) == 9     # Taurus starts from Capricorn (9th)
    assert varga_sign(lon(0, 29.9), 10) == 9  # Aries 10th part -> Capricorn


def test_d16_d20_d24_starts():
    assert varga_sign(lon(1, 0.5), 16) == 4   # fixed -> Leo
    assert varga_sign(lon(2, 0.5), 16) == 8   # dual -> Sagittarius
    assert varga_sign(lon(1, 0.5), 20) == 8   # fixed -> Sagittarius
    assert varga_sign(lon(2, 0.5), 20) == 4   # dual -> Leo
    assert varga_sign(lon(0, 0.5), 24) == 4   # odd -> Leo
    assert varga_sign(lon(1, 0.5), 24) == 3   # even -> Cancer


@pytest.mark.parametrize("longitude,expected", [
    (lon(0, 2), 0), (lon(0, 7), 10), (lon(0, 12), 8), (lon(0, 20), 2), (lon(0, 27), 6),
    (lon(1, 2), 1), (lon(1, 7), 5), (lon(1, 15), 11), (lon(1, 22), 9), (lon(1, 27), 7),
])
def test_trimsamsa(longitude, expected):
    assert varga_sign(longitude, 30) == expected


def test_d12_and_d60():
    assert varga_sign(lon(3, 2.6), 12) == 4
    assert varga_sign(lon(3, 0.6), 60) == 4   # 2nd shashtiamsa of Cancer -> Leo
    assert varga_sign(lon(0, 29.9), 60) == 11  # 60th part counts 59 signs on


def test_all_divisions_in_range():
    for n in (1, 2, 3, 7, 9, 10, 12, 16, 20, 24, 30, 60):
        for i in range(0, 3600, 7):
            assert 0 <= varga_sign(i / 10, n) <= 11


# ------------------------------------------------------------------ nakshatra / dasha
def test_nakshatra_boundaries():
    assert nakshatra_info(0.0)["name"] == "Ashwini"
    assert nakshatra_info(13.3334)["name"] == "Bharani"
    assert nakshatra_info(359.99)["name"] == "Revati" and nakshatra_info(359.99)["pada"] == 4
    assert nakshatra_info(3.4)["pada"] == 2


def test_vimshottari_totals():
    birth = datetime(2000, 1, 1, tzinfo=timezone.utc)
    d = vimshottari(0.0, birth)  # Moon at 0° Ashwini -> full Ketu dasha
    assert d["starting_lord"] == "ketu"
    assert d["balance_at_birth_years"] == pytest.approx(7)
    periods = d["periods"]
    total = periods[-1].end - periods[0].start
    assert total.total_seconds() / 86400 / 365.25 == pytest.approx(120)
    for maha in periods:
        assert maha.children[0].lord == maha.lord
        assert maha.children[0].start == maha.start and maha.children[-1].end == maha.end
        for antar in maha.children:
            assert antar.children[0].start == antar.start and antar.children[-1].end == antar.end


def test_vimshottari_balance_midway():
    # Moon half-way through Bharani (Venus, 20y) -> 10y balance
    d = vimshottari(13.3333333 + 6.6666667, datetime(2000, 1, 1, tzinfo=timezone.utc))
    assert d["starting_lord"] == "venus"
    assert d["balance_at_birth_years"] == pytest.approx(10, abs=1e-5)
    chain = current_periods(d["periods"], datetime(2000, 1, 2, tzinfo=timezone.utc))
    assert [p.level for p in chain] == [1, 2, 3]


# ------------------------------------------------------------------ time zones
def test_india_war_time_offset_1943():
    r = resolve_birth_time(date(1943, 6, 1), time(10, 0), tz_name="Asia/Kolkata", longitude=77.2)
    assert r.offset_hours == pytest.approx(6.5)
    assert any("1950" in w for w in r.warnings)


def test_ist_modern():
    r = resolve_birth_time(date(1990, 1, 1), time(10, 0), tz_name="Asia/Kolkata", longitude=77.2)
    assert r.offset_hours == pytest.approx(5.5)
    assert r.utc.hour == 4 and r.utc.minute == 30


def test_dst_gap_warning():
    r = resolve_birth_time(date(2021, 3, 14), time(2, 30), tz_name="America/New_York", longitude=-74)
    assert any("did not exist" in w for w in r.warnings)


def test_unknown_birth_time_is_flagged():
    c = compute_chart(BirthInput(date(1990, 5, 5), None, 13.08, 80.27, "Asia/Kolkata"))
    assert c["lagna"]["reliable"] is False
    assert c["dasha"]["reliable"] is False
    assert "moon_sign_certain" in c["uncertainty"]
    assert any("unknown" in w.lower() for w in c["warnings"])


def test_uncertainty_window_reports_unstable_vargas():
    c = compute_chart(BirthInput(date(1990, 5, 5), time(6, 0), 13.08, 80.27, "Asia/Kolkata",
                                 time_uncertainty_minutes=30))
    assert c["uncertainty"]["stable"]["D60"] is False  # D60 lagna changes every ~2 minutes
