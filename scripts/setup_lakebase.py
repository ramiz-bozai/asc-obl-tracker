#!/usr/bin/env python3
"""Create the Lakebase Postgres tables and load the mock data for the ASC/OBL tracker demo.

Run from the project root with the PG* variables of the Lakebase database (see README: Lakebase):

    PGHOST=... PGUSER=you@company.com LAKEBASE_ENDPOINT=projects/.../endpoints/primary \
    DATABRICKS_PROFILE=<profile> python scripts/setup_lakebase.py --grant <app service principal client id>

Idempotent: tables are dropped and reloaded on every run (mock data only!).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from server import config, seed  # noqa: E402
from server.lakebase import OAuthConnection, conninfo, workspace  # noqa: E402
from server.schema import CONFIG_TABLES, OPS_TABLES, lakebase_views, pg_ddl  # noqa: E402


def create_views(conn) -> None:
    print("Creating reporting views ...")
    conn.execute("CREATE SCHEMA IF NOT EXISTS reporting")
    for name, ddl in lakebase_views().items():
        conn.execute(f"DROP VIEW IF EXISTS reporting.{name}")  # column types may change between versions
        conn.execute(ddl)
        print(f"  reporting.{name}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--presenter", help="E-mail of the person running the demo (defaults to the signed-in user)")
    ap.add_argument("--grant", help="Application ID of the app's service principal (gets read/write access)")
    ap.add_argument("--presenter-name", default="Alex Morgan", help="Display name for the presenter (fictional by default)")
    ap.add_argument("--views-only", action="store_true", help="Only (re)create the reporting views")
    args = ap.parse_args()

    me = workspace().current_user.me()
    presenter = (args.presenter or me.user_name).lower()
    print(f"Presenter identity: {presenter}")

    conn = OAuthConnection.connect(conninfo(), autocommit=True)
    try:
        if args.views_only:
            create_views(conn)
            return
        print("Creating schemas ...")
        conn.execute(f"CREATE SCHEMA IF NOT EXISTS {config.CONFIG_SCHEMA}")
        conn.execute(f"CREATE SCHEMA IF NOT EXISTS {config.OPS_SCHEMA}")

        print("Creating tables ...")
        for schema, tables in ((config.CONFIG_SCHEMA, CONFIG_TABLES), (config.OPS_SCHEMA, OPS_TABLES)):
            for name, spec in tables.items():
                for stmt in pg_ddl(schema, name, spec):
                    conn.execute(stmt)

        print("Generating and loading mock data ...")
        ref = seed.build_reference(presenter, args.presenter_name)
        hist = seed.build_history(ref)
        with conn.transaction():
            for schema, tables, data in (
                (config.CONFIG_SCHEMA, CONFIG_TABLES, ref),
                (config.OPS_SCHEMA, OPS_TABLES, hist),
            ):
                for name, spec in tables.items():
                    cols = [c for c, _, _ in spec["columns"]]
                    rows = data[name]
                    sql = f"INSERT INTO {schema}.{name} ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))})"
                    with conn.cursor() as cur:
                        cur.executemany(sql, [tuple(r.get(c) for c in cols) for r in rows])
                    print(f"  {schema}.{name}: {len(rows)} rows")

        create_views(conn)

        if args.grant:
            print("Granting app access ...")
            who = f'"{args.grant}"'
            conn.execute(f"GRANT USAGE ON SCHEMA {config.CONFIG_SCHEMA}, {config.OPS_SCHEMA} TO {who}")
            conn.execute(f"GRANT SELECT ON ALL TABLES IN SCHEMA {config.CONFIG_SCHEMA} TO {who}")
            conn.execute(f"GRANT SELECT, INSERT, DELETE ON ALL TABLES IN SCHEMA {config.OPS_SCHEMA} TO {who}")
            print(f"  granted to {args.grant}")
    finally:
        conn.close()
    print("Done.")


if __name__ == "__main__":
    main()
