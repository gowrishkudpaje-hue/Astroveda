"""Postgres access with row-level security enforced per request.

Every user-scoped query runs inside a transaction that:
  1. switches to the `authenticated` role (no BYPASSRLS), and
  2. sets `request.jwt.claims` to the verified token claims,
so Supabase's `auth.uid()` returns the caller's id and RLS policies apply.
Even a bug in an endpoint's WHERE clause cannot read another user's rows.
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from typing import Iterator

from fastapi import HTTPException, status
from psycopg import Connection
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .auth import AuthUser
from .config import get_settings

_pool: ConnectionPool | None = None


def pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        url = get_settings().database_url
        if not url:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Database is not configured on this server.")
        _pool = ConnectionPool(url, min_size=1, max_size=10, kwargs={"row_factory": dict_row}, open=True)
    return _pool


@contextmanager
def user_tx(user: AuthUser) -> Iterator[Connection]:
    with pool().connection() as conn:
        with conn.transaction():
            conn.execute("select set_config('request.jwt.claims', %s, true)", (json.dumps(user.claims),))
            conn.execute("set local role authenticated")
            yield conn


def close_pool() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None
