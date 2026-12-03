"""Unity Catalog table definitions (shared by the setup script and the SQL repository)."""
from __future__ import annotations

from . import config

# table -> ordered list of (column, sql type, comment)
CONFIG_TABLES: dict[str, dict] = {
    "facility": {
        "comment": "Facilities (clinics) that use the ASC/OBL tracker, with time zone.",
        "columns": [
            ("facility_code", "STRING", "Short facility code, e.g. CW"),
            ("facility_name", "STRING", "Display name"),
            ("timezone", "STRING", "IANA time zone used for schedule evaluation"),
            ("open_time", "STRING", "HH:MM business open time, used for backfill 'since' times"),
            ("active", "BOOLEAN", "Whether the facility is active"),
        ],
    },
    "facility_schedule": {
        "comment": "Default ASC schedule per facility and weekday (1=Mon..7=Sun). OBL is implied outside the window.",
        "columns": [
            ("facility_code", "STRING", "Facility code"),
            ("day_of_week", "INT", "ISO weekday, 1=Monday .. 7=Sunday"),
            ("no_asc", "BOOLEAN", "True when no ASC is scheduled that day (NO-ASC)"),
            ("start_time", "STRING", "HH:MM ASC window start (facility local time)"),
            ("stop_time", "STRING", "HH:MM ASC window stop (facility local time)"),
        ],
    },
    "app_user": {
        "comment": "Application users (matched to the Databricks SSO e-mail address).",
        "columns": [
            ("user_email", "STRING", "SSO e-mail address, lower case"),
            ("display_name", "STRING", "Name shown in the app"),
            ("role_label", "STRING", "Operator, Clinic Manager, VP Ops, ..."),
            ("is_demo_persona", "BOOLEAN", "Shown in the demo persona switcher (demo mode only)"),
        ],
    },
    "user_facility_access": {
        "comment": "Which facilities a user may operate, and whether they hold the sign-off role there.",
        "columns": [
            ("user_email", "STRING", "SSO e-mail address, lower case"),
            ("facility_code", "STRING", "Facility the user may operate"),
            ("can_signoff", "BOOLEAN", "Sign-off role for this facility"),
            ("is_default", "BOOLEAN", "Default facility when the user has several"),
        ],
    },
    "contact": {
        "comment": "E-mail contacts notified on mode exceptions (VP Ops: network wide, Clinic Manager: per facility).",
        "columns": [
            ("role", "STRING", "VP_OPS or CLINIC_MANAGER"),
            ("contact_name", "STRING", "Contact name"),
            ("contact_email", "STRING", "Contact e-mail"),
            ("facility_code", "STRING", "Facility (null for network-wide roles)"),
        ],
    },
}

OPS_TABLES: dict[str, dict] = {
    "mode_event": {
        "comment": "Append-only log of every accepted OBL/ASC begin and end click (the audit trail).",
        "columns": [
            ("event_id", "STRING", "Unique id"),
            ("seq", "BIGINT", "Monotonic ordering key within the table"),
            ("facility_code", "STRING", "Facility"),
            ("local_date", "DATE", "Facility-local business date"),
            ("action", "STRING", "OBL-BEG | OBL-END | ASC-BEG | ASC-END"),
            ("mode", "STRING", "OBL or ASC"),
            ("phase", "STRING", "BEG or END"),
            ("event_ts", "TIMESTAMP", "Effective time of the event (UTC). Backfilled BEG uses the scheduled time"),
            ("recorded_at", "TIMESTAMP", "Server time when the click was recorded (UTC)"),
            ("user_email", "STRING", "User that created the entry"),
            ("user_name", "STRING", "Display name of the user"),
            ("scheduled_mode", "STRING", "Mode the default schedule called for at click time"),
            ("is_backfill", "BOOLEAN", "True for the BEG/END pair created by a backfill confirmation"),
            ("exception_prompt", "STRING", "Exception prompt shown to the user, if any"),
            ("exception_response", "STRING", "Explanation typed by the user, if any"),
        ],
    },
    "daily_signoff": {
        "comment": "One row per facility and day once the daily sign-off has been recorded.",
        "columns": [
            ("facility_code", "STRING", "Facility"),
            ("local_date", "DATE", "Facility-local business date"),
            ("signed_by", "STRING", "E-mail of the user who signed off"),
            ("signed_by_name", "STRING", "Display name"),
            ("signed_at", "TIMESTAMP", "Sign-off time (UTC)"),
            ("comment", "STRING", "Sign-off comment (exceptions, huddle attendance)"),
            ("published_schedule", "STRING", "Snapshot of the published ASC schedule for that day"),
            ("exception_count", "INT", "Number of exceptions recorded that day"),
        ],
    },
    "notification_outbox": {
        "comment": "E-mail outbox. A sender job delivers rows with status PENDING (demo rows are SIMULATED).",
        "columns": [
            ("notification_id", "STRING", "Unique id"),
            ("created_at", "TIMESTAMP", "Creation time (UTC)"),
            ("facility_code", "STRING", "Facility"),
            ("local_date", "DATE", "Facility-local business date"),
            ("kind", "STRING", "MODE_EXCEPTION"),
            ("subject", "STRING", "E-mail subject"),
            ("body", "STRING", "E-mail body"),
            ("recipients", "STRING", "Comma separated recipients"),
            ("triggered_by", "STRING", "User whose action triggered the e-mail"),
            ("status", "STRING", "PENDING | SENT | SIMULATED"),
        ],
    },
}


def column_types(table: str) -> dict[str, str]:
    spec = CONFIG_TABLES.get(table) or OPS_TABLES[table]
    return {name: typ for name, typ, _ in spec["columns"]}


def lakebase_views() -> dict[str, str]:
    """The same reporting views as reporting_views(), written in Postgres SQL for the Lakebase database."""
    ev = f"{config.OPS_SCHEMA}.mode_event"
    so = f"{config.OPS_SCHEMA}.daily_signoff"
    fac = f"{config.CONFIG_SCHEMA}.facility"
    return {
        "v_mode_interval": f"""
CREATE OR REPLACE VIEW reporting.v_mode_interval AS
WITH ordered AS (
  SELECT e.*, LEAD(event_ts) OVER (PARTITION BY facility_code, local_date, mode ORDER BY seq) AS next_ts,
         LEAD(phase) OVER (PARTITION BY facility_code, local_date, mode ORDER BY seq) AS next_phase
  FROM {ev} e
)
SELECT facility_code, local_date, mode, event_ts AS mode_start,
       CASE WHEN next_phase = 'END' THEN next_ts END AS mode_end,
       CASE WHEN next_phase = 'END'
            THEN round(((extract(epoch FROM next_ts) - extract(epoch FROM event_ts)) / 60.0)::numeric, 1)::float8 END AS minutes,
       user_email AS started_by, scheduled_mode AS scheduled_mode_at_start, is_backfill,
       exception_prompt, exception_response
FROM ordered WHERE phase = 'BEG'""",
        "v_daily_status": f"""
CREATE OR REPLACE VIEW reporting.v_daily_status AS
WITH last_evt AS (
  SELECT facility_code, local_date, action AS last_action,
         ROW_NUMBER() OVER (PARTITION BY facility_code, local_date ORDER BY seq DESC) AS rn
  FROM {ev}
), agg AS (
  SELECT facility_code, local_date, count(*) AS event_count,
         count(exception_prompt) AS exception_count, min(event_ts) AS first_event, max(event_ts) AS last_event
  FROM {ev} GROUP BY facility_code, local_date
)
SELECT a.facility_code, f.facility_name, a.local_date, a.event_count, a.exception_count,
       l.last_action, (l.last_action LIKE '%-BEG') AS mode_open,
       s.signed_by, s.signed_at, s.comment AS signoff_comment,
       CASE WHEN s.signed_at IS NOT NULL THEN 'SIGNED_OFF'
            WHEN l.last_action LIKE '%-BEG' THEN 'MODE_OPEN'
            WHEN a.local_date < current_date THEN 'MISSED_SIGNOFF'
            ELSE 'AWAITING_SIGNOFF' END AS day_status
FROM agg a
JOIN last_evt l ON l.facility_code = a.facility_code AND l.local_date = a.local_date AND l.rn = 1
JOIN {fac} f ON f.facility_code = a.facility_code
LEFT JOIN {so} s ON s.facility_code = a.facility_code AND s.local_date = a.local_date""",
        "v_exception_log": f"""
CREATE OR REPLACE VIEW reporting.v_exception_log AS
SELECT facility_code, local_date, recorded_at, action, scheduled_mode, user_email, user_name,
       exception_prompt, exception_response
FROM {ev} WHERE exception_prompt IS NOT NULL""",
    }


_PG_TYPES = {"STRING": "text", "INT": "integer", "BIGINT": "bigint", "BOOLEAN": "boolean",
             "DATE": "date", "TIMESTAMP": "timestamptz"}


def pg_ddl(schema: str, table: str, spec: dict) -> list[str]:
    """Postgres DDL for one table: drop, create, and column/table comments (same model as the Delta tables)."""
    esc = lambda s: s.replace("'", "''")  # noqa: E731
    cols = ",\n  ".join(f"{n} {_PG_TYPES[t]}" for n, t, _ in spec["columns"])
    stmts = [
        f"DROP TABLE IF EXISTS {schema}.{table} CASCADE",
        f"CREATE TABLE {schema}.{table} (\n  {cols}\n)",
        f"COMMENT ON TABLE {schema}.{table} IS '{esc(spec['comment'])}'",
    ]
    stmts += [f"COMMENT ON COLUMN {schema}.{table}.{n} IS '{esc(c)}'" for n, _, c in spec["columns"]]
    return stmts


def reporting_views() -> dict[str, str]:
    ev = f"{config.OPS_CATALOG}.{config.OPS_SCHEMA}.mode_event"
    so = f"{config.OPS_CATALOG}.{config.OPS_SCHEMA}.daily_signoff"
    fac = f"{config.CONFIG_CATALOG}.{config.CONFIG_SCHEMA}.facility"
    return {
        "v_mode_interval": f"""
CREATE OR REPLACE VIEW {config.OPS_CATALOG}.reporting.v_mode_interval
COMMENT 'Mode intervals (BEG paired with the next END of the same mode), with scheduled mode at start.' AS
WITH ordered AS (
  SELECT e.*, LEAD(event_ts) OVER (PARTITION BY facility_code, local_date, mode ORDER BY seq) AS next_ts,
         LEAD(phase) OVER (PARTITION BY facility_code, local_date, mode ORDER BY seq) AS next_phase
  FROM {ev} e
)
SELECT facility_code, local_date, mode, event_ts AS mode_start,
       CASE WHEN next_phase = 'END' THEN next_ts END AS mode_end,
       CASE WHEN next_phase = 'END' THEN round((unix_timestamp(next_ts) - unix_timestamp(event_ts)) / 60.0, 1) END AS minutes,
       user_email AS started_by, scheduled_mode AS scheduled_mode_at_start, is_backfill,
       exception_prompt, exception_response
FROM ordered WHERE phase = 'BEG'""",
        "v_daily_status": f"""
CREATE OR REPLACE VIEW {config.OPS_CATALOG}.reporting.v_daily_status
COMMENT 'Per facility and day: activity, open modes, exceptions and sign-off state (Check for Signoff).' AS
WITH last_evt AS (
  SELECT facility_code, local_date, action AS last_action,
         ROW_NUMBER() OVER (PARTITION BY facility_code, local_date ORDER BY seq DESC) AS rn
  FROM {ev}
), agg AS (
  SELECT facility_code, local_date, count(*) AS event_count,
         count(exception_prompt) AS exception_count, min(event_ts) AS first_event, max(event_ts) AS last_event
  FROM {ev} GROUP BY facility_code, local_date
)
SELECT a.facility_code, f.facility_name, a.local_date, a.event_count, a.exception_count,
       l.last_action, (l.last_action LIKE '%-BEG') AS mode_open,
       s.signed_by, s.signed_at, s.comment AS signoff_comment,
       CASE WHEN s.signed_at IS NOT NULL THEN 'SIGNED_OFF'
            WHEN l.last_action LIKE '%-BEG' THEN 'MODE_OPEN'
            WHEN a.local_date < current_date() THEN 'MISSED_SIGNOFF'
            ELSE 'AWAITING_SIGNOFF' END AS day_status
FROM agg a
JOIN last_evt l ON l.facility_code = a.facility_code AND l.local_date = a.local_date AND l.rn = 1
JOIN {fac} f ON f.facility_code = a.facility_code
LEFT JOIN {so} s ON s.facility_code = a.facility_code AND s.local_date = a.local_date""",
        "v_exception_log": f"""
CREATE OR REPLACE VIEW {config.OPS_CATALOG}.reporting.v_exception_log
COMMENT 'Every recorded exception with the explanation the user gave.' AS
SELECT facility_code, local_date, recorded_at, action, scheduled_mode, user_email, user_name,
       exception_prompt, exception_response
FROM {ev} WHERE exception_prompt IS NOT NULL""",
    }
