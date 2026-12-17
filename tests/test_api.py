"""API + row-level-security integration tests.

Needs a PostgreSQL with db/local/supabase_stub.sql and the migration applied,
given as TEST_DATABASE_URL. Skipped otherwise.
"""

from __future__ import annotations

import os
import time
import uuid

import jwt
import pytest
from fastapi.testclient import TestClient

DB = os.environ.get("TEST_DATABASE_URL")
SECRET = "test-secret-at-least-32-characters-long!!"

os.environ.setdefault("SUPABASE_JWT_SECRET", SECRET)
if DB:
    os.environ["DATABASE_URL"] = DB

from app.config import get_settings  # noqa: E402

get_settings.cache_clear()
from app.main import app  # noqa: E402

client = TestClient(app)

BIRTH = {
    "birth_date": "1990-08-15", "birth_time": "06:30:00", "latitude": 13.08, "longitude": 80.27,
    "timezone": "Asia/Kolkata", "time_basis": "zone", "birth_time_uncertainty_minutes": 0,
}


def token(sub: str, role: str = "authenticated", exp_in: int = 3600) -> dict:
    t = jwt.encode({"sub": sub, "role": role, "aud": "authenticated", "exp": int(time.time()) + exp_in, "email": f"{sub[:6]}@example.com"}, SECRET, algorithm="HS256")
    return {"Authorization": f"Bearer {t}"}


def test_public_compute():
    r = client.post("/api/v1/chart/compute", json={**BIRTH, "settings": {}})
    assert r.status_code == 200, r.text
    c = r.json()
    assert set(c["vargas"]) == {f"D{n}" for n in (1, 2, 3, 7, 9, 10, 12, 16, 20, 24, 30, 60)}
    assert c["settings"]["ayanamsa"] == "lahiri"


def test_compute_validation():
    r = client.post("/api/v1/chart/compute", json={**BIRTH, "latitude": 123})
    assert r.status_code == 422
    r = client.post("/api/v1/chart/compute", json={**BIRTH, "timezone": None})
    assert r.status_code == 422
    r = client.post("/api/v1/chart/compute", json={**BIRTH, "timezone": "Mars/Olympus"})
    assert r.status_code == 422


def test_geocode_offline_and_timezone():
    r = client.get("/api/v1/geocode", params={"q": "madras"})
    assert r.json()["results"][0]["name"] == "Chennai"
    assert client.get("/api/v1/timezone", params={"lat": 12.97, "lon": 77.59}).json()["timezone"] in ("Asia/Kolkata", "Asia/Calcutta")


def test_auth_required_and_bad_tokens():
    assert client.get("/api/v1/profiles").status_code == 401
    assert client.get("/api/v1/profiles", headers={"Authorization": "Bearer nonsense"}).status_code == 401
    assert client.get("/api/v1/profiles", headers=token(str(uuid.uuid4()), exp_in=-10)).status_code == 401
    assert client.get("/api/v1/profiles", headers=token(str(uuid.uuid4()), role="anon")).status_code == 403
    forged = jwt.encode({"sub": str(uuid.uuid4()), "role": "authenticated", "aud": "authenticated", "exp": int(time.time()) + 60}, "wrong-secret-wrong-secret-wrong-secret!!", algorithm="HS256")
    assert client.get("/api/v1/profiles", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


needs_db = pytest.mark.skipif(not DB, reason="TEST_DATABASE_URL not set")


def _make_auth_user(uid: str) -> None:
    import psycopg
    with psycopg.connect(DB, autocommit=True) as c:
        c.execute("insert into auth.users (id, email) values (%s, %s) on conflict do nothing", (uid, f"{uid[:6]}@example.com"))


@needs_db
def test_profile_crud_chart_and_isolation():
    alice, bob = str(uuid.uuid4()), str(uuid.uuid4())
    _make_auth_user(alice)
    _make_auth_user(bob)
    A, B = token(alice), token(bob)

    profile = {**BIRTH, "full_name": "Alice", "birthplace": "Chennai", "relation": "self", "tradition": "tamil", "preferred_language": "ta"}
    r = client.post("/api/v1/profiles", json=profile, headers=A)
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    assert r.json()["is_primary"] is True

    # consent is required for other people
    r = client.post("/api/v1/profiles", json={**profile, "full_name": "Partner", "relation": "partner"}, headers=A)
    assert r.status_code == 422
    r = client.post("/api/v1/profiles", json={**profile, "full_name": "Partner", "relation": "partner", "consent_confirmed": True}, headers=A)
    assert r.status_code == 201

    # chart is computed, stored, then served from cache
    r1 = client.get(f"/api/v1/profiles/{pid}/chart", headers=A)
    assert r1.status_code == 200, r1.text
    assert r1.json()["chart"]["cached"] is False
    r2 = client.get(f"/api/v1/profiles/{pid}/chart", headers=A)
    assert r2.json()["chart"]["cached"] is True
    assert r2.json()["chart"]["planets"] == r1.json()["chart"]["planets"]
    assert len(r2.json()["chart"]["dasha"]["current"]) == 3

    # Bob cannot see, read, chart, edit or delete Alice's profile
    assert client.get("/api/v1/profiles", headers=B).json() == []
    assert client.get(f"/api/v1/profiles/{pid}", headers=B).status_code == 404
    assert client.get(f"/api/v1/profiles/{pid}/chart", headers=B).status_code == 404
    assert client.put(f"/api/v1/profiles/{pid}", json=profile, headers=B).status_code == 404
    assert client.delete(f"/api/v1/profiles/{pid}", headers=B).status_code == 404

    # Even raw SQL as Bob (RLS) sees none of Alice's stored chart rows
    import json

    import psycopg
    with psycopg.connect(DB) as c:
        c.execute("select set_config('request.jwt.claims', %s, true)", (json.dumps({"sub": bob, "role": "authenticated"}),))
        c.execute("set local role authenticated")
        for t in ("birth_profiles", "birth_charts", "planetary_positions", "divisional_charts", "dasha_periods"):
            assert c.execute(f"select count(*) from public.{t}").fetchone()[0] == 0, t
        with pytest.raises(psycopg.Error):
            c.execute("insert into public.birth_profiles (user_id, full_name, birth_date, birthplace, latitude, longitude, timezone) values (%s,'x','2000-01-01','x',0,0,'UTC')", (alice,))

    # preferences round-trip
    r = client.put("/api/v1/me/preferences", json={"tradition": "kerala", "chart_style": "south", "preferred_language": "ml", "display_name": "Alice"}, headers=A)
    assert r.status_code == 200 and r.json()["preferences"]["tradition"] == "kerala" and r.json()["onboarded"] is True

    # update invalidates chart cache; delete removes data
    r = client.put(f"/api/v1/profiles/{pid}", json={**profile, "birth_time": "07:30:00"}, headers=A)
    assert r.status_code == 200
    assert client.get(f"/api/v1/profiles/{pid}/chart", headers=A).json()["chart"]["cached"] is False
    assert client.delete("/api/v1/me/data", headers=A).status_code == 204
    assert client.get("/api/v1/profiles", headers=A).json() == []
