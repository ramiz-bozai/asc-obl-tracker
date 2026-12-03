"""Runtime configuration (all overridable with environment variables)."""
from __future__ import annotations

import os


def _flag(name: str, default: str) -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


# Demo mode enables the persona switcher, the demo clock and "reset day".
# Turn OFF in production: identity then comes only from the Databricks Apps proxy headers.
DEMO_MODE = _flag("DEMO_MODE", "true")

# "lakebase" = Lakebase Postgres (default, fastest), "sql" = Unity Catalog Delta tables via a SQL warehouse,
# "memory" = local dev/tests only.
STORE = os.getenv("STORE", "lakebase").strip().lower()

# Lakebase Postgres (Autoscaling). PG* variables are injected by the app's database resource.
LAKEBASE_ENDPOINT = os.getenv("LAKEBASE_ENDPOINT", "")  # projects/<p>/branches/<b>/endpoints/<e>
PG_HOST = os.getenv("PGHOST", "")
PG_PORT = os.getenv("PGPORT", "5432")
PG_DATABASE = os.getenv("PGDATABASE", "asc_obl")
PG_USER = os.getenv("PGUSER", "")
PG_SSLMODE = os.getenv("PGSSLMODE", "require")

CONFIG_CATALOG = os.getenv("CONFIG_CATALOG", "asc_obl_config")
CONFIG_SCHEMA = os.getenv("CONFIG_SCHEMA", "reference")
OPS_CATALOG = os.getenv("OPS_CATALOG", "asc_obl_ops")
OPS_SCHEMA = os.getenv("OPS_SCHEMA", "tracker")

WAREHOUSE_ID = os.getenv("DATABRICKS_WAREHOUSE_ID", "")
DATABRICKS_PROFILE = os.getenv("DATABRICKS_PROFILE")  # local dev only

# Identity used when running locally without the Apps proxy headers.
LOCAL_USER = os.getenv("LOCAL_USER", "presenter@example.org")

# Minimum explanation length for exception prompts.
MIN_EXPLANATION_CHARS = int(os.getenv("MIN_EXPLANATION_CHARS", "8"))

CONFIG_CACHE_SECONDS = int(os.getenv("CONFIG_CACHE_SECONDS", "30"))

# Business hours fallback (used for "since" times when no ASC window applies).
DEFAULT_OPEN_TIME = os.getenv("DEFAULT_OPEN_TIME", "07:00")


def t_config(table: str) -> str:
    return f"`{CONFIG_CATALOG}`.`{CONFIG_SCHEMA}`.`{table}`"


def t_ops(table: str) -> str:
    return f"`{OPS_CATALOG}`.`{OPS_SCHEMA}`.`{table}`"
