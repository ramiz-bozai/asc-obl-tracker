# ASC / OBL Tracker

A Databricks App that records when a clinic switches between **ASC** and **OBL** mode, explains any exception against the
default schedule, and closes each day with a permissioned sign-off.

- **Front end:** React + TypeScript (Vite), custom CSS
- **Back end:** FastAPI
- **Data:** Lakebase Postgres (Autoscaling), registered in Unity Catalog for SQL and dashboards
- **Mock data:** fictional people, facilities and schedule, so you can deploy and demo without touching real records

The customer-facing design is kept in a separate design plan, outside this repository.

## Contents

1. [What you need](#what-you-need)
2. [Deploy to a workspace (10 steps)](#deploy-to-a-workspace-10-steps)
3. [Run locally (optional)](#run-locally-optional)
4. [Configuration](#configuration)
5. [Troubleshooting](#troubleshooting)
6. [Project layout](#project-layout)

## What you need

| Requirement | Notes |
|---|---|
| Databricks workspace | With **Databricks Apps** and **Lakebase (Autoscaling)** enabled |
| Permissions | Create apps, create Lakebase projects and databases, and (optionally) create Unity Catalog catalogs |
| Databricks CLI | Recent version. The `databricks postgres` commands are in Beta |
| Python 3.12 and [uv](https://docs.astral.sh/uv/) | Used for the setup script and local runs |
| Node.js 18 or newer | Used to build the front end |

Values you will fill in. Replace each placeholder with your own value (keep the angle brackets out):

| Placeholder | What it is | Example |
|---|---|---|
| `<profile>` | Name of your Databricks CLI profile | `my-workspace` |
| `<workspace-url>` | URL of your workspace | `https://my-workspace.cloud.databricks.com` |
| `<you@company.com>` | Your sign-in email | `jane@company.com` |
| `<endpoint-path>` | Lakebase endpoint path (found in Step 3) | `projects/asc-obl-tracker/branches/main/endpoints/primary` |
| `<endpoint-host>` | Lakebase endpoint host (found in Step 3) | `ep-xxxx.database.<region>.cloud.databricks.com` |
| `<app-client-id>` | Service principal client ID of the app (found in Step 6) | `a1b2c3d4-...` |

The examples use the project name `asc-obl-tracker`. You can use any project name, but then update `app.yaml` to match (Step 4).

## Deploy to a workspace (10 steps)

Run every command from the project root (the folder that contains `app.yaml`).

### Step 1: Log in with the Databricks CLI

```bash
databricks auth login --host <workspace-url> --profile <profile>
databricks current-user me --profile <profile>
```

A browser window opens for sign-in. The second command should print your user name. If it does not, fix the login before continuing.

### Step 2: Create the Lakebase project

```bash
databricks postgres create-project asc-obl-tracker \
  --json '{"spec": {"display_name": "ASC/OBL Tracker"}}' --profile <profile>
```

Creating a project can take a few minutes. Step 3 shows the branch and database names it created.

### Step 3: Find the branch, endpoint and database

```bash
# Branch names (usually "main" or "production")
databricks postgres list-branches projects/asc-obl-tracker --profile <profile> -o json

# Endpoint path and host for the branch you want to use
databricks postgres list-endpoints projects/asc-obl-tracker/branches/<branch> --profile <profile> -o json

# Database name (the tracker expects "asc_obl")
databricks postgres list-databases projects/asc-obl-tracker/branches/<branch> --profile <profile> -o json
```

Write down:

- the endpoint **path** (`projects/.../endpoints/...`), used in Step 4
- the endpoint **host** (`ep-...`), used in Step 7
- the database name. This guide uses `asc_obl`. If it is missing, create it with `databricks postgres create-database` (see `--help` for the arguments)

### Step 4: Point the app at your endpoint

Open `app.yaml` and set `LAKEBASE_ENDPOINT` to the endpoint path from Step 3:

```yaml
- name: LAKEBASE_ENDPOINT
  value: <endpoint-path>
```

### Step 5 (optional): Register the database in Unity Catalog

This lets SQL warehouses, dashboards and Genie query the tracker tables. The app does not need it.

```bash
databricks postgres create-catalog asc_obl_lakebase --profile <profile> \
  --json '{"spec": {"branch": "projects/asc-obl-tracker/branches/<branch>", "postgres_database": "asc_obl"}}'
```

### Step 6: Create the app and attach the database

```bash
databricks apps create asc-obl-tracker --profile <profile>
```

Then, in the workspace UI, add the database to the app as a resource:

1. Open **Compute > Apps > asc-obl-tracker**, then **Edit**.
2. Under **Resources**, add a **Postgres (Lakebase)** resource.
3. Set the resource name to `lakebase`, the branch to `<branch>`, the database to `asc_obl`, and the permission to `CAN_CONNECT_AND_CREATE`.
4. Save.

Labels can differ slightly between workspace versions. The important values are the branch, database and permission.

Databricks then sets `PGHOST`, `PGPORT`, `PGDATABASE` and `PGUSER` for the app. `app.yaml` also expects a SQL warehouse resource named `sql-warehouse`. The default store does not use it. If your deployment reports a missing resource, add any SQL warehouse under that name.

Copy the app's **service principal client ID** from the app page, or run `databricks apps get asc-obl-tracker --profile <profile> -o json`. You need it in Step 7.

### Step 7: Create the tables and load the mock data

Set up the local Python environment once:

```bash
uv venv --python 3.12 .venv
uv pip install -r requirements-dev.txt --python .venv/bin/python
```

Then run the setup script:

```bash
PGHOST=<endpoint-host> PGUSER=<you@company.com> \
LAKEBASE_ENDPOINT=<endpoint-path> \
DATABRICKS_PROFILE=<profile> \
  .venv/bin/python scripts/setup_lakebase.py --grant <app-client-id>
```

This script:

- creates the `reference` and `tracker` schemas and tables
- loads the mock data (fictional users, facilities and schedule)
- grants the app's service principal read and write access
- makes the signed-in user the **Presenter**, with access to every facility
- creates the reporting views in the `reporting` schema (`v_mode_interval`, `v_daily_status`, `v_exception_log`)

Notes:

- The script drops and reloads the tracker tables each time. Re-run it to reset the mock data.
- To change the presenter's display name, add `--presenter-name "Name"`. The default is `Alex Morgan`.
- To rebuild only the reporting views, add `--views-only`.

### Step 8: Build the front end

```bash
cd frontend && npm install && npm run build && cd ..
```

The built app is already in `frontend/dist`. You only need this step if you change the front end.

### Step 9: Upload the code and deploy

```bash
databricks sync . /Workspace/Users/<you@company.com>/asc-obl-tracker --profile <profile> \
  --exclude node_modules --exclude .venv --exclude frontend/src --exclude tests --full

databricks apps deploy asc-obl-tracker \
  --source-code-path /Workspace/Users/<you@company.com>/asc-obl-tracker --profile <profile>
```

Wait for the deployment to finish. Check its status with `databricks apps get asc-obl-tracker --profile <profile>`.

### Step 10: Open the app and check it

1. Open the app URL shown by `databricks apps get`, and sign in.
2. In demo mode (`DEMO_MODE` set to `"true"` in `app.yaml`), the **Demo tools** button at the bottom right lets you switch user, set a simulated clock and reset the day.
3. When you are ready for real use, set `DEMO_MODE` to `"false"` in `app.yaml` and run Step 9 again. Demo tools and the persona switcher are then turned off. Only users listed in `asc_obl_config.reference.user_facility_access` can use the app.

## Run locally (optional)

Use this to develop the app without deploying it.

```bash
# 1. Python environment and tests
uv venv --python 3.12 .venv && uv pip install -r requirements-dev.txt --python .venv/bin/python
.venv/bin/python -m pytest -q

# 2. Back end with in-memory mock data (no Databricks connection needed)
STORE=memory .venv/bin/python -m uvicorn app:app --port 8000

# 3. Front end with hot reload, in a second terminal (proxies /api to port 8000)
cd frontend && npm install && npm run dev
```

To run against your Lakebase database instead, use the variables from Step 7 and start the back end without `STORE=memory`:

```bash
DATABRICKS_PROFILE=<profile> PGHOST=<endpoint-host> PGUSER=<you@company.com> PGDATABASE=asc_obl \
LAKEBASE_ENDPOINT=<endpoint-path> LOCAL_USER=<you@company.com> \
  .venv/bin/python -m uvicorn app:app --port 8000
```

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `STORE` | `lakebase` | `lakebase` (live tables), `sql` (Delta through a SQL warehouse, fallback), `memory` (local runs and tests only) |
| `LAKEBASE_ENDPOINT` | set in `app.yaml` | Endpoint used to mint OAuth tokens. Set it to your endpoint (Step 4) |
| `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER` | injected by the app resource | Lakebase connection |
| `DATABRICKS_WAREHOUSE_ID` | from app resource | SQL warehouse, only used when `STORE=sql` |
| `CONFIG_CATALOG` / `OPS_CATALOG` | `asc_obl_config` / `asc_obl_ops` | Delta catalog names, only used when `STORE=sql` |
| `DEMO_MODE` | `true` | Persona switcher, demo clock and reset day. **Set to `false` for real use** |
| `MIN_EXPLANATION_CHARS` | `8` | Minimum length of an exception explanation |

## Identity

Behind Databricks Apps, the signed-in user arrives in the `X-Forwarded-Email` header and is matched to
`asc_obl_config.reference.user_facility_access`. A user with no rows sees a "not set up" screen. In demo mode, an
`X-Demo-User` header can switch to a mock persona. It is ignored when `DEMO_MODE` is `false`.

## Troubleshooting

| Symptom | What to check |
|---|---|
| "You are not set up yet" | The signed-in email is not in `user_facility_access`. Add the user, or sign in as the presenter |
| App starts but cannot reach the database | The Lakebase resource is attached (Step 6), with `CAN_CONNECT_AND_CREATE`, and Step 7 ran with the correct `--grant` |
| Deployment complains about `sql-warehouse` | Add any SQL warehouse as a resource named `sql-warehouse` (Step 6) |
| Data looks old or wrong | Re-run `scripts/setup_lakebase.py` to reload the mock data |
| Token or connection errors locally | Check that `DATABRICKS_PROFILE` points to a logged-in profile (Step 1) |

## Optional: Delta store (fallback)

The Delta version uses the same app with `STORE=sql`. It needs a SQL warehouse and creates two catalogs, `asc_obl_config`
and `asc_obl_ops`, with the same reporting views in `asc_obl_ops.reporting`:

```bash
.venv/bin/python scripts/setup_data.py --profile <profile> --warehouse <sql-warehouse-id>
```

## Project layout

```
app.py                  FastAPI app, identity headers, API routes, serves frontend/dist
app.yaml                Databricks Apps config (command, environment, warehouse resource)
server/
  rules.py              decision table loader and lookup
  service.py            schedule evaluation, actions, sign-off, board, reports
  lakebase.py           Lakebase connection pool (OAuth token per connection)
  repo_lakebase.py      Lakebase store (default)
  repo_sql.py           Delta store through a SQL warehouse (STORE=sql, fallback)
  repo_memory.py        in-memory store for local runs and tests
  schema.py             table and view definitions
  seed.py               mock data generator (fictional people, schedule)
  decision_table.csv    the 40-row action rules, loaded as data
scripts/
  setup_lakebase.py     creates Lakebase tables, views and mock data (default)
  setup_data.py         Delta version (STORE=sql)
tests/                  rules, service flow and seed-consistency tests
frontend/               React app (frontend/dist is what gets deployed)
docs/                   screenshots
```
