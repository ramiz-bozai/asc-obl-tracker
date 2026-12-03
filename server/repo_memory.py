"""In-memory store for local development and tests (STORE=memory)."""
from __future__ import annotations

import threading
from datetime import date
from typing import Any

from . import config, seed


class MemoryRepo:
    def __init__(self, presenter_email: str | None = None, with_history: bool = True):
        self._lock = threading.RLock()
        ref = seed.build_reference(presenter_email or config.LOCAL_USER, "Presenter")
        self._ref = ref
        hist = seed.build_history(ref) if with_history else {"mode_event": [], "daily_signoff": [], "notification_outbox": []}
        self._events: list[dict] = list(hist["mode_event"])
        self._signoffs: list[dict] = list(hist["daily_signoff"])
        self._notifs: list[dict] = list(hist["notification_outbox"])

    # ---- reference -------------------------------------------------------------------
    def facilities(self) -> list[dict]:
        return [dict(f) for f in self._ref["facility"] if f["active"]]

    def schedules(self) -> dict[str, dict[int, dict]]:
        out: dict[str, dict[int, dict]] = {}
        for r in self._ref["facility_schedule"]:
            out.setdefault(r["facility_code"], {})[int(r["day_of_week"])] = dict(r)
        return out

    def user(self, email: str) -> dict | None:
        email = email.lower()
        return next((dict(u) for u in self._ref["app_user"] if u["user_email"] == email), None)

    def access(self, email: str) -> list[dict]:
        email = email.lower()
        return [dict(a) for a in self._ref["user_facility_access"] if a["user_email"] == email]

    def personas(self) -> list[dict]:
        return [dict(u) for u in self._ref["app_user"] if u["is_demo_persona"]]

    def contacts(self, facility_code: str) -> list[dict]:
        return [
            dict(c)
            for c in self._ref["contact"]
            if c["facility_code"] in (None, facility_code)
        ]

    # ---- tracker ---------------------------------------------------------------------
    def events(self, facility_code: str, local_date: date) -> list[dict]:
        d = local_date.isoformat()
        with self._lock:
            rows = [e for e in self._events if e["facility_code"] == facility_code and e["local_date"] == d]
        return sorted((dict(e) for e in rows), key=lambda e: e["seq"])

    def events_multi(self, codes: list[str], local_date: date) -> list[dict]:
        d = local_date.isoformat()
        with self._lock:
            rows = [e for e in self._events if e["facility_code"] in codes and e["local_date"] == d]
        return sorted((dict(e) for e in rows), key=lambda e: e["seq"])

    def exceptions(self, codes: list[str], since: date) -> list[dict]:
        s = since.isoformat()
        with self._lock:
            rows = [
                e for e in self._events
                if e["facility_code"] in codes and e["local_date"] >= s and e["exception_prompt"]
            ]
        return sorted((dict(e) for e in rows), key=lambda e: e["recorded_at"], reverse=True)

    def signoff(self, facility_code: str, local_date: date) -> dict | None:
        d = local_date.isoformat()
        with self._lock:
            return next(
                (dict(s) for s in self._signoffs if s["facility_code"] == facility_code and s["local_date"] == d),
                None,
            )

    def signoffs_multi(self, codes: list[str], local_date: date) -> list[dict]:
        d = local_date.isoformat()
        with self._lock:
            return [dict(s) for s in self._signoffs if s["facility_code"] in codes and s["local_date"] == d]

    def recent_signoffs(self, codes: list[str], since: date) -> list[dict]:
        s = since.isoformat()
        with self._lock:
            return [dict(x) for x in self._signoffs if x["facility_code"] in codes and x["local_date"] >= s]

    def day_summaries(self, codes: list[str], since: date) -> list[dict]:
        s = since.isoformat()
        with self._lock:
            rows = sorted(
                (e for e in self._events if e["facility_code"] in codes and e["local_date"] >= s),
                key=lambda e: e["seq"],
            )
        out: dict[tuple[str, str], dict] = {}
        for e in rows:
            key = (e["facility_code"], e["local_date"])
            row = out.setdefault(
                key,
                {"facility_code": key[0], "local_date": key[1], "event_count": 0, "exception_count": 0, "last_action": None},
            )
            row["event_count"] += 1
            row["exception_count"] += 1 if e["exception_prompt"] else 0
            row["last_action"] = e["action"]
        return list(out.values())

    def add_events(self, rows: list[dict[str, Any]]) -> None:
        with self._lock:
            self._events.extend(dict(r) for r in rows)

    def add_signoff(self, row: dict[str, Any]) -> None:
        with self._lock:
            self._signoffs.append(dict(row))

    def add_notifications(self, rows: list[dict[str, Any]]) -> None:
        with self._lock:
            self._notifs.extend(dict(r) for r in rows)

    def notifications(self, codes: list[str], limit: int = 30) -> list[dict]:
        with self._lock:
            rows = [n for n in self._notifs if n["facility_code"] in codes]
        rows.sort(key=lambda n: n["created_at"], reverse=True)
        return [dict(r) for r in rows[:limit]]

    def reset_day(self, facility_code: str, local_date: date) -> None:
        d = local_date.isoformat()
        with self._lock:
            self._events = [e for e in self._events if not (e["facility_code"] == facility_code and e["local_date"] == d)]
            self._signoffs = [s for s in self._signoffs if not (s["facility_code"] == facility_code and s["local_date"] == d)]
            self._notifs = [n for n in self._notifs if not (n["facility_code"] == facility_code and n["local_date"] == d)]
