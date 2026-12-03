# ASC / OBL Tracker

Databricks App that replaces the per-facility Excel/VBA "ASC/OBL tracker". Facilities record when a clinic enters
ASC or OBL mode, exceptions against the default schedule are explained and escalated, and a permissioned daily
sign-off closes the day. See [docs/DESIGN_PLAN.md](docs/DESIGN_PLAN.md) for the customer-facing design.

- **Front end:** React + TypeScript (Vite), custom CSS, no UI framework
- **Back end:** FastAPI
- **Data:** Lakebase Postgres (Autoscaling) for the live tracker and the reporting views. Registered in Unity Catalog as `asc_obl_lakebase`. The Delta store code remains as a fallback (`STORE=sql`). Its catalogs were deleted, so run `scripts/setup_data.py` to recreate them before using it
- **Rules:** [server/decision_table.csv](server/decision_table.csv) (40 rows, loaded as data)

```
app.py                  FastAPI app, identity headers, API routes, serves frontend/dist
app.yaml                Databricks Apps config (command, env, warehouse resource)
server/
  rules.py              decision table loader and lookup
  service.py            schedule evaluation, actions, sign-off, board, reports
  lakebase.py           Lakebase connection pool (OAuth token per connection)
  repo_lakebase.py      Lakebase store (default)
  repo_sql.py           Delta store through a SQL warehouse (STORE=sql, fallback)
  repo_memory.py        in-memory store for local dev and tests
  schema.py             table and view definitions
  seed.py               mock data generator (fictional people, customer schedule)
scripts/setup_lakebase.py  creates the Lakebase tables and loads mock data (default)
scripts/setup_data.py   Delta version: catalogs, tables, views and mock data (STORE=sql)
tests/                  rules, service flow and seed-consistency tests
frontend/               React app (build output in frontend/dist is deployed)
docs/                   design plan and screenshots
```

## Run locally

```bash
uv venv --python 3.12 .venv && uv pip install -r requirements-dev.txt --python .venv/bin/python
.venv/bin/python -m pytest -q

# Fast loop with no Databricks connection (in-memory mock data)
STORE=memory .venv/bin/python -m uvicorn app:app --port 8000

# Against Lakebase (needs a CLI profile and the database connection; see "Lakebase" below)
DATABRICKS_PROFILE=<profile> PGHOST=<endpoint host> PGUSER=<your email> PGDATABASE=asc_obl \
  LAKEBASE_ENDPOINT=projects/asc-obl-tracker/branches/production/endpoints/primary LOCAL_USER=<your email> \
  .venv/bin/python -m uvicorn app:app --port 8000

# Front end dev server (proxies /api to :8000)
cd frontend && npm install && npm run dev
```

## Lakebase

The live tracker runs on a Lakebase Autoscaling project (`asc-obl-tracker`, database `asc_obl`, branch `production`).

```bash
# One-time: create the project (already done in the demo workspace)
databricks postgres create-project asc-obl-tracker --json '{"spec": {"display_name": "ASC/OBL Tracker"}}' -p <profile>
# Endpoint host for local use
databricks postgres list-endpoints projects/asc-obl-tracker/branches/production -p <profile> -o json
# Register the database in Unity Catalog so SQL and dashboards can read it (catalog asc_obl_lakebase)
databricks postgres create-catalog asc_obl_lakebase -p <profile> --json '{"spec": {"branch": "projects/asc-obl-tracker/branches/production", "postgres_database": "asc_obl"}}'
```

Attach the database to the app as a resource (`postgres` type, permission `CAN_CONNECT_AND_CREATE`). Databricks then
sets `PGHOST`, `PGPORT`, `PGDATABASE` and `PGUSER` for the app's service principal. `app.yaml` supplies
`LAKEBASE_ENDPOINT`, which is needed to mint OAuth tokens.

## Create the data

```bash
PGHOST=<endpoint host> PGUSER=<your email> LAKEBASE_ENDPOINT=projects/asc-obl-tracker/branches/production/endpoints/primary \
  DATABRICKS_PROFILE=<profile> .venv/bin/python scripts/setup_lakebase.py --grant <app service principal client id>
```

Creates the `reference` and `tracker` schemas and tables, loads the mock data, and grants the app's service principal
read and write access. The signed-in user becomes the "Presenter" with access to every facility. Re-running recreates the
mock tables.

The setup also creates the reporting views in the `reporting` schema (`v_mode_interval`, `v_daily_status`,
`v_exception_log`). To rebuild only the views, run the same script with `--views-only`.

The Delta version (`scripts/setup_data.py`, used with `STORE=sql`) creates its own copy of the views in `asc_obl_ops.reporting`.

## Deploy

```bash
cd frontend && npm run build && cd ..
databricks sync . /Workspace/Users/<you>/asc-obl-tracker -p <profile> --exclude node_modules --exclude .venv --exclude frontend/src --exclude tests --full
databricks apps deploy asc-obl-tracker --source-code-path /Workspace/Users/<you>/asc-obl-tracker -p <profile>
```

The app needs the Lakebase database as a resource (see "Lakebase"). The SQL warehouse is only needed for `STORE=sql`.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `STORE` | `lakebase` | `lakebase` (live tables), `sql` (Delta through a SQL warehouse, fallback), `memory` (local tests only) |
| `LAKEBASE_ENDPOINT` | set in `app.yaml` | Endpoint used to mint OAuth tokens |
| `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER` | injected by the app resource | Lakebase connection |
| `DATABRICKS_WAREHOUSE_ID` | from app resource | SQL warehouse (only for `STORE=sql`) |
| `CONFIG_CATALOG` / `OPS_CATALOG` | `asc_obl_config` / `asc_obl_ops` | Delta catalog names (only for `STORE=sql`) |
| `DEMO_MODE` | `true` | Persona switcher, demo clock, reset day. **Set to `false` in production** |
| `MIN_EXPLANATION_CHARS` | `8` | Minimum length of an exception explanation |

## Identity

Behind Databricks Apps the signed-in user arrives in the `X-Forwarded-Email` header and is matched to
`asc_obl_config.reference.user_facility_access`. A user with no rows sees a "not set up" screen. In demo mode an
`X-Demo-User` header can switch to a seeded persona; it is ignored when `DEMO_MODE=false`.
