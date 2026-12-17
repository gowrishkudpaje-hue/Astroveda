"""Supabase access-token verification for FastAPI.

The browser signs in with Supabase Auth and sends its access token as
`Authorization: Bearer <jwt>`. We verify the signature, expiry and audience
here, then pass the verified claims to Postgres so row-level security applies.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import httpx
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import Settings, get_settings

_bearer = HTTPBearer(auto_error=False)
_jwks_cache: dict[str, Any] = {"keys": None, "fetched": 0.0}


@dataclass
class AuthUser:
    id: str
    email: str | None
    claims: dict[str, Any]


def _jwks(settings: Settings) -> jwt.PyJWKSet:
    if _jwks_cache["keys"] is None or time.time() - _jwks_cache["fetched"] > 600:
        url = settings.supabase_url.rstrip("/") + "/auth/v1/.well-known/jwks.json"
        resp = httpx.get(url, timeout=5)
        resp.raise_for_status()
        _jwks_cache["keys"] = jwt.PyJWKSet.from_dict(resp.json())
        _jwks_cache["fetched"] = time.time()
    return _jwks_cache["keys"]


def verify_token(token: str, settings: Settings) -> dict[str, Any]:
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Malformed token") from exc

    alg = header.get("alg")
    opts = {"require": ["exp", "sub"]}
    try:
        if alg == "HS256":
            if not settings.supabase_jwt_secret:
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "HS256 tokens not accepted")
            return jwt.decode(token, settings.supabase_jwt_secret, algorithms=["HS256"],
                              audience=settings.supabase_jwt_audience, options=opts)
        if alg in ("RS256", "ES256") and settings.supabase_url:
            keyset = _jwks(settings)
            key = next((k for k in keyset.keys if k.key_id == header.get("kid")), None)
            if key is None:
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Unknown signing key")
            return jwt.decode(token, key.key, algorithms=[alg],
                              audience=settings.supabase_jwt_audience, options=opts)
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired") from exc
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token") from exc
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Unsupported token")


def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    settings: Settings = Depends(get_settings),
) -> AuthUser:
    if not settings.auth_configured:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "Authentication is not configured on this server.")
    if creds is None or creds.scheme.lower() != "bearer":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in required",
                            headers={"WWW-Authenticate": "Bearer"})
    claims = verify_token(creds.credentials, settings)
    if claims.get("role") != "authenticated":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not an authenticated user token")
    return AuthUser(id=claims["sub"], email=claims.get("email"), claims=claims)
