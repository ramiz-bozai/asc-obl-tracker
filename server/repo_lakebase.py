"""Lakebase Postgres store: the same methods as repo_sql.SqlRepo, using native Postgres SQL and a connection pool."""
from __future__ import annotations

import logging
import threading
import time
from datetime import date
from typing import Any

from psycopg.rows import dict_row

from . import config
from .lakebase import make_pool
from .schema import column_types

log = logging.getLogger("tracker.pg")

_CFG = config.CONFIG_SCHEMA  # reference
_OPS = config.OPS_SCHEMA  # tracker


def _c(table: str) -> str:
    return f"{_CFG}.{table}"


def _o(table: str) -> str:
    return f"{_OPS}.{table}"


class LakebaseRepo:
    def __init__(self) -> None:
        self._pool = make_pool()
        self._cache: dict[str, tuple[float, Any]] = {}
        self._cache_lock = threading.Lock()

    # ---- plumbing --------------------------------------------------------------------
    def run(self, sql: str, params: dict[str, Any] | None = None) -> list[dict]:
        started = time.time()
        with self._pool.connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(sql, params)
                rows = cur.fetchall() if cur.description else []
        if (time.time() - started) > 1.0:
            log.warning("slow query %.0f ms: %s", (time.time() - started) * 1000, sql[:80])
        return rows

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

    def _insert(self, table: str, rows: list[dict[str, Any]]) -> None:
        if not rows:
            return
        cols = list(column_types(table))
        sql = f"INSERT INTO {_o(table)} ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))})"
        data = [tuple(row.get(c) for c in cols) for row in rows]
        with self._pool.connection() as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.executemany(sql, data)

    # ---- reference (cached) ----------------------------------------------------------
    def facilities(self) -> list[dict]:
        return self._cached(
            "facilities",
            lambda: self.run(
                f"SELECT facility_code, facility_name, timezone, open_time, active "
                f"FROM {_c('facility')} WHERE active ORDER BY facility_code"
            ),
        )

    def schedules(self) -> dict[str, dict[int, dict]]:
        def load():
            rows = self.run(
                f"SELECT facility_code, day_of_week, no_asc, start_time, stop_time FROM {_c('facility_schedule')}"
            )
            out: dict[str, dict[int, dict]] = {}
            for r in rows:
                out.setdefault(r["facility_code"], {})[int(r["day_of_week"])] = r
            return out

        return self._cached("schedules", load)

    def _all_users(self) -> dict[str, dict]:
        def load():
            rows = self.run(
                f"SELECT user_email, display_name, role_label, is_demo_persona FROM {_c('app_user')}"
            )
            return {r["user_email"]: r for r in rows}

        return self._cached("users", load)

    def _all_access(self) -> list[dict]:
        return self._cached(
            "access",
            lambda: self.run(
                f"SELECT user_email, facility_code, can_signoff, is_default FROM {_c('user_facility_access')}"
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
                f"SELECT role, contact_name, contact_email, facility_code FROM {_c('contact')}"
            ),
        )
        return [c for c in rows if c["facility_code"] in (None, facility_code)]

    # ---- tracker ---------------------------------------------------------------------
    _EVENT_COLS = (
        "event_id, seq, facility_code, local_date::text AS local_date, action, mode, phase, "
        "event_ts, recorded_at, user_email, user_name, scheduled_mode, is_backfill, exception_prompt, exception_response"
    )

    def events(self, facility_code: str, local_date: date) -> list[dict]:
        return self.run(
            f"SELECT {self._EVENT_COLS} FROM {_o('mode_event')} "
            f"WHERE facility_code = %(fc)s AND local_date = %(d)s ORDER BY seq",
            {"fc": facility_code, "d": local_date},
        )

    def events_multi(self, codes: list[str], local_date: date) -> list[dict]:
        return self.run(
            f"SELECT {self._EVENT_COLS} FROM {_o('mode_event')} "
            f"WHERE facility_code = ANY(%(codes)s) AND local_date = %(d)s ORDER BY seq",
            {"codes": codes, "d": local_date},
        )

    def exceptions(self, codes: list[str], since: date) -> list[dict]:
        return self.run(
            f"SELECT {self._EVENT_COLS} FROM {_o('mode_event')} "
            f"WHERE facility_code = ANY(%(codes)s) AND local_date >= %(s)s AND exception_prompt IS NOT NULL "
            f"ORDER BY recorded_at DESC LIMIT 200",
            {"codes": codes, "s": since},
        )

    _SIGNOFF_COLS = (
        "facility_code, local_date::text AS local_date, signed_by, signed_by_name, signed_at, "
        "comment, published_schedule, exception_count"
    )

    def signoff(self, facility_code: str, local_date: date) -> dict | None:
        rows = self.run(
            f"SELECT {self._SIGNOFF_COLS} FROM {_o('daily_signoff')} "
            f"WHERE facility_code = %(fc)s AND local_date = %(d)s LIMIT 1",
            {"fc": facility_code, "d": local_date},
        )
        return rows[0] if rows else None

    def signoffs_multi(self, codes: list[str], local_date: date) -> list[dict]:
        return self.run(
            f"SELECT {self._SIGNOFF_COLS} FROM {_o('daily_signoff')} "
            f"WHERE facility_code = ANY(%(codes)s) AND local_date = %(d)s",
            {"codes": codes, "d": local_date},
        )

    def recent_signoffs(self, codes: list[str], since: date) -> list[dict]:
        return self.run(
            f"SELECT {self._SIGNOFF_COLS} FROM {_o('daily_signoff')} "
            f"WHERE facility_code = ANY(%(codes)s) AND local_date >= %(s)s",
            {"codes": codes, "s": since},
        )

    def day_summaries(self, codes: list[str], since: date) -> list[dict]:
        return self.run(
            f"""
            SELECT facility_code, local_date::text AS local_date,
                   count(*) AS event_count, count(exception_prompt) AS exception_count,
                   (array_agg(action ORDER BY seq DESC))[1] AS last_action
            FROM {_o('mode_event')}
            WHERE facility_code = ANY(%(codes)s) AND local_date >= %(s)s
            GROUP BY facility_code, local_date""",
            {"codes": codes, "s": since},
        )

    def add_events(self, rows: list[dict[str, Any]]) -> None:
        self._insert("mode_event", rows)

    def add_signoff(self, row: dict[str, Any]) -> None:
        self._insert("daily_signoff", [row])

    def add_notifications(self, rows: list[dict[str, Any]]) -> None:
        self._insert("notification_outbox", rows)

    def notifications(self, codes: list[str], limit: int = 30) -> list[dict]:
        return self.run(
            f"SELECT notification_id, created_at, facility_code, local_date::text AS local_date, kind, "
            f"subject, body, recipients, triggered_by, status FROM {_o('notification_outbox')} "
            f"WHERE facility_code = ANY(%(codes)s) ORDER BY created_at DESC LIMIT {int(limit)}",
            {"codes": codes},
        )

    def reset_day(self, facility_code: str, local_date: date) -> None:
        p = {"fc": facility_code, "d": local_date}
        for table in ("mode_event", "daily_signoff", "notification_outbox"):
            self.run(f"DELETE FROM {_o(table)} WHERE facility_code = %(fc)s AND local_date = %(d)s", p)
