"""Unity Catalog store: Delta tables read and written through a Databricks SQL warehouse."""
from __future__ import annotations

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from typing import Any

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import (
    Disposition,
    Format,
    StatementParameterListItem,
    StatementState,
)

from . import config
from .schema import column_types
from .timeutil import UTC, parse_ts

log = logging.getLogger("tracker.sql")

_INT_TYPES = {"INT", "LONG", "BIGINT", "SHORT", "BYTE", "TINYINT", "SMALLINT"}


def _convert(value: Any, type_name: str) -> Any:
    if value is None:
        return None
    t = (type_name or "").upper()
    if t == "BOOLEAN":
        return str(value).lower() == "true"
    if t in _INT_TYPES:
        return int(value)
    if t in {"DOUBLE", "FLOAT", "DECIMAL"}:
        return float(value)
    if t == "TIMESTAMP":
        return parse_ts(value)
    return value  # STRING, DATE (ISO text)


def _param(name: str, value: Any, sql_type: str | None = None) -> StatementParameterListItem:
    if value is None:
        return StatementParameterListItem(name=name, value=None, type=sql_type or "STRING")
    if isinstance(value, bool):
        return StatementParameterListItem(name=name, value="true" if value else "false", type="BOOLEAN")
    if isinstance(value, int):
        return StatementParameterListItem(name=name, value=str(value), type="BIGINT")
    if isinstance(value, datetime):
        text = value.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S.%f")
        return StatementParameterListItem(name=name, value=text, type="TIMESTAMP")
    if isinstance(value, date):
        return StatementParameterListItem(name=name, value=value.isoformat(), type="DATE")
    return StatementParameterListItem(name=name, value=str(value), type=sql_type or "STRING")


class SqlRepo:
    def __init__(self) -> None:
        if not config.WAREHOUSE_ID:
            raise RuntimeError("DATABRICKS_WAREHOUSE_ID is not set")
        if config.DATABRICKS_PROFILE:
            self._w = WorkspaceClient(profile=config.DATABRICKS_PROFILE)
        else:
            self._w = WorkspaceClient()
        self._cache: dict[str, tuple[float, Any]] = {}
        self._cache_lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=6)

    # ---- plumbing --------------------------------------------------------------------
    def run(self, sql: str, params: list[StatementParameterListItem] | None = None) -> list[dict]:
        started = time.time()
        resp = self._w.statement_execution.execute_statement(
            statement=sql,
            warehouse_id=config.WAREHOUSE_ID,
            parameters=params or None,
            wait_timeout="50s",
            disposition=Disposition.INLINE,
            format=Format.JSON_ARRAY,
        )
        # Poll if the warehouse was cold and the call returned early.
        while resp.status and resp.status.state in (StatementState.PENDING, StatementState.RUNNING):
            time.sleep(1.0)
            resp = self._w.statement_execution.get_statement(resp.statement_id)
        if not resp.status or resp.status.state != StatementState.SUCCEEDED:
            msg = resp.status.error.message if resp.status and resp.status.error else "unknown error"
            raise RuntimeError(f"SQL failed: {msg}\n{sql[:300]}")
        log.debug("sql %.0f ms: %s", (time.time() - started) * 1000, sql[:100].replace("\n", " "))
        if not resp.manifest or not resp.result or not resp.result.data_array:
            return []
        cols = [(c.name, c.type_name.value if c.type_name else "STRING") for c in resp.manifest.schema.columns]
        return [
            {name: _convert(v, typ) for (name, typ), v in zip(cols, row)} for row in resp.result.data_array
        ]

    def _cached(self, key: str, fn):
        now = time.time()
        with self._cache_lock:
            hit = self._cache.get(key)
            if hit and now - hit[0] < config.CONFIG_CACHE_SECONDS:
                return hit[1]
        value = fn()
        with self._cache_lock:
            self._cache[key] = (now, value)
        return value

    @staticmethod
    def _in_clause(prefix: str, values: list[str]) -> tuple[str, list[StatementParameterListItem]]:
        names = [f":{prefix}{i}" for i in range(len(values))]
        return ", ".join(names) or "NULL", [_param(f"{prefix}{i}", v) for i, v in enumerate(values)]

    def _insert(self, table_fqn: str, table: str, rows: list[dict[str, Any]]) -> None:
        if not rows:
            return
        types = column_types(table)
        cols = list(types)
        values_sql: list[str] = []
        params: list[StatementParameterListItem] = []
        for i, row in enumerate(rows):
            names = []
            for c in cols:
                pname = f"p{i}_{c}"
                names.append(f":{pname}")
                params.append(_param(pname, row.get(c), types[c] if types[c] in {"STRING", "DATE", "TIMESTAMP"} else None))
            values_sql.append("(" + ", ".join(names) + ")")
        sql = f"INSERT INTO {table_fqn} ({', '.join(cols)}) VALUES {', '.join(values_sql)}"
        self.run(sql, params)
        self._cache.pop(f"day:{table}", None)

    # ---- reference (cached) ----------------------------------------------------------
    def facilities(self) -> list[dict]:
        return self._cached(
            "facilities",
            lambda: self.run(
                f"SELECT facility_code, facility_name, timezone, open_time, active "
                f"FROM {config.t_config('facility')} WHERE active ORDER BY facility_code"
            ),
        )

    def schedules(self) -> dict[str, dict[int, dict]]:
        def load():
            rows = self.run(
                f"SELECT facility_code, day_of_week, no_asc, start_time, stop_time "
                f"FROM {config.t_config('facility_schedule')}"
            )
            out: dict[str, dict[int, dict]] = {}
            for r in rows:
                out.setdefault(r["facility_code"], {})[int(r["day_of_week"])] = r
            return out

        return self._cached("schedules", load)

    def _all_users(self) -> dict[str, dict]:
        def load():
            rows = self.run(
                f"SELECT user_email, display_name, role_label, is_demo_persona FROM {config.t_config('app_user')}"
            )
            return {r["user_email"]: r for r in rows}

        return self._cached("users", load)

    def _all_access(self) -> list[dict]:
        return self._cached(
            "access",
            lambda: self.run(
                f"SELECT user_email, facility_code, can_signoff, is_default "
                f"FROM {config.t_config('user_facility_access')}"
            ),
        )

    def user(self, email: str) -> dict | None:
        return self._all_users().get(email.lower())

    def access(self, email: str) -> list[dict]:
        return [a for a in self._all_access() if a["user_email"] == email.lower()]

    def personas(self) -> list[dict]:
        return [u for u in self._all_users().values() if u["is_demo_persona"]]

    def contacts(self, facility_code: str) -> list[dict]:
        rows = self._cached(
            "contacts",
            lambda: self.run(
                f"SELECT role, contact_name, contact_email, facility_code FROM {config.t_config('contact')}"
            ),
        )
        return [c for c in rows if c["facility_code"] in (None, facility_code)]

    # ---- tracker ---------------------------------------------------------------------
    _EVENT_COLS = (
        "event_id, seq, facility_code, CAST(local_date AS STRING) AS local_date, action, mode, phase, "
        "event_ts, recorded_at, user_email, user_name, scheduled_mode, is_backfill, exception_prompt, exception_response"
    )

    def events(self, facility_code: str, local_date: date) -> list[dict]:
        return self.run(
            f"SELECT {self._EVENT_COLS} FROM {config.t_ops('mode_event')} "
            f"WHERE facility_code = :fc AND local_date = :d ORDER BY seq",
            [_param("fc", facility_code), _param("d", local_date)],
        )

    def events_multi(self, codes: list[str], local_date: date) -> list[dict]:
        clause, params = self._in_clause("f", codes)
        return self.run(
            f"SELECT {self._EVENT_COLS} FROM {config.t_ops('mode_event')} "
            f"WHERE facility_code IN ({clause}) AND local_date = :d ORDER BY seq",
            params + [_param("d", local_date)],
        )

    def exceptions(self, codes: list[str], since: date) -> list[dict]:
        clause, params = self._in_clause("f", codes)
        return self.run(
            f"SELECT {self._EVENT_COLS} FROM {config.t_ops('mode_event')} "
            f"WHERE facility_code IN ({clause}) AND local_date >= :s AND exception_prompt IS NOT NULL "
            f"ORDER BY recorded_at DESC LIMIT 200",
            params + [_param("s", since)],
        )

    _SIGNOFF_COLS = (
        "facility_code, CAST(local_date AS STRING) AS local_date, signed_by, signed_by_name, signed_at, "
        "comment, published_schedule, exception_count"
    )

    def signoff(self, facility_code: str, local_date: date) -> dict | None:
        rows = self.run(
            f"SELECT {self._SIGNOFF_COLS} FROM {config.t_ops('daily_signoff')} "
            f"WHERE facility_code = :fc AND local_date = :d LIMIT 1",
            [_param("fc", facility_code), _param("d", local_date)],
        )
        return rows[0] if rows else None

    def signoffs_multi(self, codes: list[str], local_date: date) -> list[dict]:
        clause, params = self._in_clause("f", codes)
        return self.run(
            f"SELECT {self._SIGNOFF_COLS} FROM {config.t_ops('daily_signoff')} "
            f"WHERE facility_code IN ({clause}) AND local_date = :d",
            params + [_param("d", local_date)],
        )

    def recent_signoffs(self, codes: list[str], since: date) -> list[dict]:
        clause, params = self._in_clause("f", codes)
        return self.run(
            f"SELECT {self._SIGNOFF_COLS} FROM {config.t_ops('daily_signoff')} "
            f"WHERE facility_code IN ({clause}) AND local_date >= :s",
            params + [_param("s", since)],
        )

    def day_summaries(self, codes: list[str], since: date) -> list[dict]:
        clause, params = self._in_clause("f", codes)
        return self.run(
            f"""
            SELECT facility_code, CAST(local_date AS STRING) AS local_date,
                   count(*) AS event_count, count(exception_prompt) AS exception_count,
                   max_by(action, seq) AS last_action
            FROM {config.t_ops('mode_event')}
            WHERE facility_code IN ({clause}) AND local_date >= :s
            GROUP BY facility_code, local_date""",
            params + [_param("s", since)],
        )

    def add_events(self, rows: list[dict[str, Any]]) -> None:
        self._insert(config.t_ops("mode_event"), "mode_event", rows)

    def add_signoff(self, row: dict[str, Any]) -> None:
        self._insert(config.t_ops("daily_signoff"), "daily_signoff", [row])

    def add_notifications(self, rows: list[dict[str, Any]]) -> None:
        self._insert(config.t_ops("notification_outbox"), "notification_outbox", rows)

    def notifications(self, codes: list[str], limit: int = 30) -> list[dict]:
        clause, params = self._in_clause("f", codes)
        return self.run(
            f"SELECT notification_id, created_at, facility_code, CAST(local_date AS STRING) AS local_date, kind, "
            f"subject, body, recipients, triggered_by, status FROM {config.t_ops('notification_outbox')} "
            f"WHERE facility_code IN ({clause}) ORDER BY created_at DESC LIMIT {int(limit)}",
            params,
        )

    def reset_day(self, facility_code: str, local_date: date) -> None:
        p = [_param("fc", facility_code), _param("d", local_date)]
        for table in ("mode_event", "daily_signoff", "notification_outbox"):
            self.run(f"DELETE FROM {config.t_ops(table)} WHERE facility_code = :fc AND local_date = :d", p)
