from __future__ import annotations

import hashlib
import json
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from psycopg.types.json import Jsonb

from ..auth import AuthUser, current_user
from ..db import user_tx
from ..schemas import ChartSettings, PreferencesIn, ProfileIn
from .chart import ENGINE_VERSION, run_chart

router = APIRouter(prefix="/api/v1", tags=["profiles"])

PROFILE_COLS = [
    "relation", "full_name", "gender", "birth_date", "birth_time", "birth_time_uncertainty_minutes",
    "time_basis", "fixed_offset_hours", "birthplace", "state", "country", "latitude", "longitude",
    "timezone", "preferred_language", "tradition", "consent_confirmed", "is_primary",
]


def _ensure_user(conn, user: AuthUser) -> None:
    conn.execute("insert into public.users (id) values (%s) on conflict (id) do nothing", (user.id,))
    conn.execute("insert into public.astrology_preferences (user_id) values (%s) on conflict (user_id) do nothing", (user.id,))


def _serialize(row: dict) -> dict:
    out = dict(row)
    for k in ("birth_date", "birth_time", "created_at", "updated_at"):
        if out.get(k) is not None:
            out[k] = out[k].isoformat()
    for k in ("fixed_offset_hours",):
        if out.get(k) is not None:
            out[k] = float(out[k])
    out.pop("user_id", None)
    return out


# ---------------------------------------------------------------- me / prefs
@router.get("/me")
def me(user: AuthUser = Depends(current_user)) -> dict:
    with user_tx(user) as conn:
        _ensure_user(conn, user)
        u = conn.execute("select display_name, preferred_language, onboarded_at from public.users where id = %s", (user.id,)).fetchone()
        p = conn.execute("select tradition, chart_style, ayanamsa, node_type, dasha_year_days, theme from public.astrology_preferences where user_id = %s", (user.id,)).fetchone()
        n = conn.execute("select count(*) as n from public.birth_profiles").fetchone()["n"]
    p["dasha_year_days"] = float(p["dasha_year_days"])
    return {
        "id": user.id,
        "email": user.email,
        "display_name": u["display_name"],
        "preferred_language": u["preferred_language"],
        "onboarded": u["onboarded_at"] is not None,
        "preferences": p,
        "profile_count": n,
    }


@router.put("/me/preferences")
def update_preferences(body: PreferencesIn, user: AuthUser = Depends(current_user)) -> dict:
    with user_tx(user) as conn:
        _ensure_user(conn, user)
        conn.execute(
            "update public.astrology_preferences set tradition=%s, chart_style=%s, ayanamsa=%s, node_type=%s, "
            "dasha_year_days=%s, theme=%s where user_id=%s",
            (body.tradition, body.chart_style, body.ayanamsa, body.node_type, body.dasha_year_days, body.theme, user.id),
        )
        conn.execute(
            "update public.users set preferred_language=%s, display_name=coalesce(%s, display_name), "
            "onboarded_at=coalesce(onboarded_at, now()) where id=%s",
            (body.preferred_language, body.display_name, user.id),
        )
    return me(user)


@router.delete("/me/data", status_code=204)
def delete_my_data(user: AuthUser = Depends(current_user)) -> Response:
    """Deletes every birth profile, chart, report, card and chat of the caller.
    Deleting the login itself is done from Supabase Auth (see README)."""
    with user_tx(user) as conn:
        conn.execute("select public.delete_my_data()")
    return Response(status_code=204)


# ---------------------------------------------------------------- profiles
@router.get("/profiles")
def list_profiles(user: AuthUser = Depends(current_user)) -> list[dict]:
    with user_tx(user) as conn:
        rows = conn.execute("select * from public.birth_profiles order by is_primary desc, created_at").fetchall()
    return [_serialize(r) for r in rows]


@router.post("/profiles", status_code=201)
def create_profile(body: ProfileIn, user: AuthUser = Depends(current_user)) -> dict:
    data = body.model_dump()
    with user_tx(user) as conn:
        _ensure_user(conn, user)
        if data["is_primary"]:
            conn.execute("update public.birth_profiles set is_primary = false where is_primary")
        else:
            n = conn.execute("select count(*) as n from public.birth_profiles").fetchone()["n"]
            data["is_primary"] = n == 0
        cols = ", ".join(["user_id", *PROFILE_COLS])
        ph = ", ".join(["%s"] * (len(PROFILE_COLS) + 1))
        row = conn.execute(
            f"insert into public.birth_profiles ({cols}) values ({ph}) returning *",
            (user.id, *[data[c] for c in PROFILE_COLS]),
        ).fetchone()
    return _serialize(row)


def _get_profile(conn, profile_id: UUID) -> dict:
    row = conn.execute("select * from public.birth_profiles where id = %s", (str(profile_id),)).fetchone()
    if row is None:  # RLS makes other users' rows invisible -> 404, no existence leak
        raise HTTPException(404, "Profile not found")
    return row


@router.get("/profiles/{profile_id}")
def get_profile(profile_id: UUID, user: AuthUser = Depends(current_user)) -> dict:
    with user_tx(user) as conn:
        return _serialize(_get_profile(conn, profile_id))


@router.put("/profiles/{profile_id}")
def update_profile(profile_id: UUID, body: ProfileIn, user: AuthUser = Depends(current_user)) -> dict:
    data = body.model_dump()
    with user_tx(user) as conn:
        _get_profile(conn, profile_id)
        if data["is_primary"]:
            conn.execute("update public.birth_profiles set is_primary = false where is_primary and id <> %s", (str(profile_id),))
        sets = ", ".join(f"{c} = %s" for c in PROFILE_COLS)
        row = conn.execute(
            f"update public.birth_profiles set {sets} where id = %s returning *",
            (*[data[c] for c in PROFILE_COLS], str(profile_id)),
        ).fetchone()
        # Birth data changed -> cached charts are stale.
        conn.execute("delete from public.birth_charts where profile_id = %s", (str(profile_id),))
    return _serialize(row)


@router.delete("/profiles/{profile_id}", status_code=204)
def delete_profile(profile_id: UUID, user: AuthUser = Depends(current_user)) -> Response:
    with user_tx(user) as conn:
        res = conn.execute("delete from public.birth_profiles where id = %s", (str(profile_id),))
        if res.rowcount == 0:
            raise HTTPException(404, "Profile not found")
    return Response(status_code=204)


# ---------------------------------------------------------------- chart for profile
def _settings_from_prefs(p: dict) -> ChartSettings:
    return ChartSettings(ayanamsa=p["ayanamsa"], node=p["node_type"], dasha_year_days=float(p["dasha_year_days"]))


@router.get("/profiles/{profile_id}/chart")
def profile_chart(profile_id: UUID, user: AuthUser = Depends(current_user)) -> dict:
    from ..schemas import BirthData

    with user_tx(user) as conn:
        _ensure_user(conn, user)
        prof = _get_profile(conn, profile_id)
        prefs = conn.execute("select * from public.astrology_preferences where user_id = %s", (user.id,)).fetchone()
        settings = _settings_from_prefs(prefs)
        birth = BirthData(
            birth_date=prof["birth_date"], birth_time=prof["birth_time"],
            birth_time_uncertainty_minutes=prof["birth_time_uncertainty_minutes"],
            latitude=prof["latitude"], longitude=prof["longitude"], timezone=prof["timezone"],
            time_basis=prof["time_basis"],
            fixed_offset_hours=float(prof["fixed_offset_hours"]) if prof["fixed_offset_hours"] is not None else None,
        )
        key = json.dumps({"b": birth.model_dump(mode="json"), "s": settings.model_dump(), "v": ENGINE_VERSION}, sort_keys=True)
        input_hash = hashlib.sha256(key.encode()).hexdigest()

        cached = conn.execute(
            "select id, result from public.birth_charts where profile_id = %s and input_hash = %s",
            (str(profile_id), input_hash),
        ).fetchone()
        if cached:
            result = cached["result"]
            # Current dasha depends on "now"; recompute that small part.
            from datetime import datetime, timezone

            from ..engine.dasha import DashaPeriod, current_periods

            def rebuild(d):
                return DashaPeriod(d["lord"], d["level"], datetime.fromisoformat(d["start"]), datetime.fromisoformat(d["end"]),
                                   [rebuild(c) for c in d.get("children", [])])
            chain = current_periods([rebuild(p) for p in result["dasha"]["periods"]], datetime.now(timezone.utc))
            result["dasha"]["current"] = [{"lord": p.lord, "level": p.level, "start": p.start.isoformat(), "end": p.end.isoformat()} for p in chain]
            result["chart_id"] = str(cached["id"])
            result["cached"] = True
            return {"profile": _serialize(prof), "chart": result}

        result = run_chart(birth, settings)
        _store_chart(conn, user, prof, result, settings, input_hash)
        result["cached"] = False
        return {"profile": _serialize(prof), "chart": result}


def _store_chart(conn, user: AuthUser, prof: dict, result: dict, settings: ChartSettings, input_hash: str) -> None:
    jn = result["janma_nakshatra"]
    row = conn.execute(
        "insert into public.birth_charts (user_id, profile_id, engine_version, settings, input_hash, lagna_longitude, "
        "moon_sign, nakshatra, nakshatra_pada, result) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) returning id",
        (user.id, str(prof["id"]), ENGINE_VERSION, Jsonb(result["settings"]), input_hash, result["lagna"]["longitude"],
         result["rashi"]["sign"], jn["index"], jn["pada"], Jsonb(result)),
    ).fetchone()
    chart_id = row["id"]
    result["chart_id"] = str(chart_id)
    with conn.cursor() as cur:
        cur.executemany(
            "insert into public.planetary_positions (user_id, chart_id, planet, longitude, latitude, speed, sign, house, "
            "nakshatra, pada, retrograde, dignity) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            [(user.id, chart_id, k, p["longitude"], p["latitude"], p["speed"], p["sign"], p["house"],
              p["nakshatra"]["index"], p["nakshatra"]["pada"], p["retrograde"], p["dignity"]) for k, p in result["planets"].items()],
        )
        cur.executemany(
            "insert into public.divisional_charts (user_id, chart_id, division, lagna_sign, placements) values (%s,%s,%s,%s,%s)",
            [(user.id, chart_id, v["division"], v["lagna_sign"], Jsonb(v["placements"])) for v in result["vargas"].values()],
        )
        for maha in result["dasha"]["periods"]:
            mid = cur.execute(
                "insert into public.dasha_periods (user_id, chart_id, level, lord, starts_at, ends_at) values (%s,%s,1,%s,%s,%s) returning id",
                (user.id, chart_id, maha["lord"], maha["start"], maha["end"]),
            ).fetchone()["id"]
            cur.executemany(
                "insert into public.dasha_periods (user_id, chart_id, level, lord, parent_id, starts_at, ends_at) values (%s,%s,2,%s,%s,%s,%s)",
                [(user.id, chart_id, a["lord"], mid, a["start"], a["end"]) for a in maha.get("children", [])],
            )
