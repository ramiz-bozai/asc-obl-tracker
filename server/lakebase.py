"""Lakebase Postgres connections: a pool where every new connection gets a fresh OAuth token.

Inside Databricks Apps the attached database resource provides PGHOST, PGPORT, PGDATABASE and PGUSER, and the
app's service principal authenticates with a short-lived token from the workspace. Locally, set the same PG*
variables and use DATABRICKS_PROFILE. Tokens last one hour, so connections are recycled after 45 minutes.
"""
from __future__ import annotations

import threading

import psycopg
from databricks.sdk import WorkspaceClient
from psycopg_pool import ConnectionPool

from . import config

_client: WorkspaceClient | None = None
_client_lock = threading.Lock()


def workspace() -> WorkspaceClient:
    global _client
    with _client_lock:
        if _client is None:
            _client = WorkspaceClient(profile=config.DATABRICKS_PROFILE) if config.DATABRICKS_PROFILE else WorkspaceClient()
        return _client


class OAuthConnection(psycopg.Connection):
    """psycopg connection that authenticates with a freshly minted Lakebase OAuth token."""

    @classmethod
    def connect(cls, conninfo: str = "", **kwargs):
        kwargs["password"] = workspace().postgres.generate_database_credential(endpoint=config.LAKEBASE_ENDPOINT).token
        return super().connect(conninfo, **kwargs)


def conninfo() -> str:
    return (
        f"host={config.PG_HOST} port={config.PG_PORT} dbname={config.PG_DATABASE} "
        f"user={config.PG_USER} sslmode={config.PG_SSLMODE}"
    )


def make_pool(open_timeout: float = 30.0) -> ConnectionPool:
    if not (config.PG_HOST and config.LAKEBASE_ENDPOINT):
        raise RuntimeError("Set PGHOST and LAKEBASE_ENDPOINT (see README: Lakebase)")
    pool = ConnectionPool(
        conninfo=conninfo(),
        connection_class=OAuthConnection,
        kwargs={"autocommit": True},
        min_size=1,
        max_size=10,
        max_lifetime=2700,
        open=False,
    )
    pool.open(wait=True, timeout=open_timeout)  # fail fast if the database is unreachable
    return pool
