#!/usr/bin/env python3
"""Create the Unity Catalog objects and load mock data for the ASC/OBL tracker demo.

    python scripts/setup_data.py --profile <profile> --warehouse <id> [--presenter you@company.com]
    python scripts/setup_data.py ... --grant <app-service-principal-client-id>

Idempotent: tables are re-created and reloaded on every run (mock data only!).
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from databricks.sdk import WorkspaceClient  # noqa: E402
from databricks.sdk.service.sql import StatementState  # noqa: E402

from server import config, seed  # noqa: E402
from server.schema import CONFIG_TABLES, OPS_TABLES, reporting_views  # noqa: E402
from server.timeutil import UTC  # noqa: E402


def literal(value, sql_type: str) -> str:
    if value is None:
        return "NULL"
    if sql_type == "BOOLEAN":
        return "true" if value else "false"
    if sql_type in {"INT", "BIGINT"}:
        return str(int(value))
    if sql_type == "TIMESTAMP":
        if isinstance(value, datetime):
            value = value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f+00:00")
        return f"CAST('{value}' AS TIMESTAMP)"
    if sql_type == "DATE":
        if isinstance(value, date):
            value = value.isoformat()
        return f"CAST('{value}' AS DATE)"
    return "'" + str(value).replace("\\", "\\\\").replace("'", "''") + "'"


class Runner:
    def __init__(self, profile: str | None, warehouse: str):
        self.w = WorkspaceClient(profile=profile) if profile else WorkspaceClient()
        self.warehouse = warehouse

    def sql(self, statement: str):
        resp = self.w.statement_execution.execute_statement(
            statement=statement, warehouse_id=self.warehouse, wait_timeout="50s"
        )
        while resp.status.state in (StatementState.PENDING, StatementState.RUNNING):
            time.sleep(1.5)
            resp = self.w.statement_execution.get_statement(resp.statement_id)
        if resp.status.state != StatementState.SUCCEEDED:
            raise SystemExit(f"SQL failed: {resp.status.error.message}\n{statement[:400]}")
        return resp


def create_table(r: Runner, catalog: str, schema: str, table: str, spec: dict) -> None:
    esc = lambda s: s.replace("'", "''")  # noqa: E731
    cols = ",\n  ".join(f"{n} {t} COMMENT '{esc(c)}'" for n, t, c in spec["columns"])
    r.sql(f"CREATE OR REPLACE TABLE `{catalog}`.`{schema}`.`{table}` (\n  {cols}\n) COMMENT '{esc(spec['comment'])}'")


def load(r: Runner, catalog: str, schema: str, table: str, spec: dict, rows: list[dict], batch: int = 150) -> None:
    cols = [(n, t) for n, t, _ in spec["columns"]]
    names = ", ".join(n for n, _ in cols)
    for i in range(0, len(rows), batch):
        chunk = rows[i : i + batch]
        values = ",\n".join("(" + ", ".join(literal(row.get(n), t) for n, t in cols) + ")" for row in chunk)
        r.sql(f"INSERT INTO `{catalog}`.`{schema}`.`{table}` ({names}) VALUES\n{values}")
    print(f"  {catalog}.{schema}.{table}: {len(rows)} rows")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default=config.DATABRICKS_PROFILE)
    ap.add_argument("--warehouse", default=config.WAREHOUSE_ID, required=not config.WAREHOUSE_ID)
    ap.add_argument("--presenter", help="E-mail of the person running the demo (defaults to the CLI user)")
    ap.add_argument("--grant", help="Service principal client id (application id) of the deployed app")
    ap.add_argument("--grants-only", action="store_true")
    args = ap.parse_args()

    r = Runner(args.profile, args.warehouse)
    cc, cs, oc, os_ = config.CONFIG_CATALOG, config.CONFIG_SCHEMA, config.OPS_CATALOG, config.OPS_SCHEMA

    if args.grant:
        who = f"`{args.grant}`"
        for cat in (cc, oc):
            r.sql(f"GRANT USE CATALOG ON CATALOG `{cat}` TO {who}")
        r.sql(f"GRANT USE SCHEMA, SELECT ON SCHEMA `{cc}`.`{cs}` TO {who}")
        r.sql(f"GRANT USE SCHEMA, SELECT, MODIFY ON SCHEMA `{oc}`.`{os_}` TO {who}")
        print(f"Granted app access to {args.grant}")
        if args.grants_only:
            return

    presenter = (args.presenter or r.w.current_user.me().user_name).lower()
    presenter_name = r.w.current_user.me().display_name or "Presenter"
    print(f"Presenter identity: {presenter}")

    print("Creating catalogs and schemas ...")
    r.sql(f"CREATE CATALOG IF NOT EXISTS `{cc}` COMMENT 'ASC/OBL Tracker: reference and configuration data (mock)'")
    r.sql(f"CREATE CATALOG IF NOT EXISTS `{oc}` COMMENT 'ASC/OBL Tracker: operational tracker data and reporting (mock)'")
    r.sql(f"CREATE SCHEMA IF NOT EXISTS `{cc}`.`{cs}` COMMENT 'Facilities, schedules, users, contacts'")
    r.sql(f"CREATE SCHEMA IF NOT EXISTS `{oc}`.`{os_}` COMMENT 'Mode events, sign-offs, notification outbox'")
    r.sql(f"CREATE SCHEMA IF NOT EXISTS `{oc}`.`reporting` COMMENT 'Views for dashboards and sign-off checks'")

    print("Creating tables ...")
    for name, spec in CONFIG_TABLES.items():
        create_table(r, cc, cs, name, spec)
    for name, spec in OPS_TABLES.items():
        create_table(r, oc, os_, name, spec)

    print("Generating and loading mock data ...")
    ref = seed.build_reference(presenter, presenter_name)
    hist = seed.build_history(ref)
    for name, spec in CONFIG_TABLES.items():
        load(r, cc, cs, name, spec, ref[name])
    for name, spec in OPS_TABLES.items():
        load(r, oc, os_, name, spec, hist[name])

    print("Creating reporting views ...")
    for name, ddl in reporting_views().items():
        r.sql(ddl)
        print(f"  {oc}.reporting.{name}")

    print("Done.")


if __name__ == "__main__":
    main()
