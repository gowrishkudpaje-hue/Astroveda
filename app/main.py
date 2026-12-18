from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

from .config import Settings, get_settings
from .db import close_pool
from .engine import ephemeris
from .geo.geocoder import geocode, timezone_at
from .routers import chart, insights, match, profiles, reports


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield
    close_pool()


app = FastAPI(title="AstroVeda AI API", version="0.2.0", lifespan=lifespan)

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def security_headers(request, call_next):
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["Cache-Control"] = "no-store"
    return resp


app.include_router(chart.router)
app.include_router(profiles.router)
app.include_router(match.router)
app.include_router(insights.router)
app.include_router(reports.router)


@app.get("/api/v1/health")
def health(s: Settings = Depends(get_settings)) -> dict:
    return {
        "status": "ok",
        "ephemeris": ephemeris.ephemeris_source(),
        "auth_configured": s.auth_configured,
        "database_configured": bool(s.database_url),
        "geocoder": "nominatim" if (s.geocoder_enabled and s.geocoder_user_agent) else "offline_gazetteer",
    }


@app.get("/api/v1/geocode")
def geocode_endpoint(q: str = Query(..., min_length=2, max_length=200), s: Settings = Depends(get_settings)) -> dict:
    return geocode(q, s)


@app.get("/api/v1/timezone")
def timezone_endpoint(lat: float = Query(..., ge=-90, le=90), lon: float = Query(..., ge=-180, le=180)) -> dict:
    return {"timezone": timezone_at(lat, lon)}
