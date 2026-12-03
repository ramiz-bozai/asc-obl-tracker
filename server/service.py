"""Business logic: schedule evaluation, rules, sign-off, board and reports."""
from __future__ import annotations

import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from typing import Any

from . import config, rules
from .timeutil import (
    UTC,
    fmt_hhmm,
    fmt_time,
    local_dt,
    minutes,
    parse_hhmm,
    tz_of,
    utcnow,
)

DOW_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
ACTION_LABELS = {
    "OBL-BEG": "OBL Begin",
    "OBL-END": "OBL End",
    "ASC-BEG": "ASC Begin",
    "ASC-END": "ASC End",
}


class AccessError(Exception):
    pass


def _label(window) -> str:
    if not window:
        return "NO-ASC"
    return f"{fmt_hhmm(window['start'])} - {fmt_hhmm(window['stop'])}"


class Tracker:
    def __init__(self, repo) -> None:
        self.repo = repo
        self._locks: dict[str, threading.Lock] = {}
        self._locks_guard = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=8)

    def _load_day(self, code: str, day: date, until: datetime | None = None) -> tuple[list[dict], dict | None]:
        """Read events and sign-off for a day concurrently (each warehouse round trip is ~1s).

        `until` (demo clock only) hides anything that "has not happened yet" at the simulated time.
        """
        f_events = self._pool.submit(self.repo.events, code, day)
        f_signoff = self._pool.submit(self.repo.signoff, code, day)
        events, signoff = f_events.result(), f_signoff.result()
        if until is not None:
            events = [e for e in events if e["event_ts"] <= until]
            if signoff and signoff["signed_at"] > until:
                signoff = None
        return events, signoff

    def _until(self, as_of: str | None, now_utc: datetime) -> datetime | None:
        return now_utc if (config.DEMO_MODE and as_of) else None

    # ---------------------------------------------------------------- identity & access
    def principal(self, email: str) -> dict | None:
        user = self.repo.user(email)
        access = self.repo.access(email)
        if not user or not access:
            return None
        facilities = {f["facility_code"]: f for f in self.repo.facilities()}
        rows = []
        for a in access:
            f = facilities.get(a["facility_code"])
            if f:
                rows.append({**f, "can_signoff": bool(a["can_signoff"]), "is_default": bool(a["is_default"])})
        rows.sort(key=lambda r: (not r["is_default"], r["facility_code"]))
        if not rows:
            return None
        return {
            "email": user["user_email"],
            "name": user["display_name"],
            "role_label": user["role_label"],
            "facilities": rows,
            "default_facility": next((r["facility_code"] for r in rows if r["is_default"]), rows[0]["facility_code"]),
        }

    def _facility_for(self, principal: dict, code: str) -> dict:
        for f in principal["facilities"]:
            if f["facility_code"] == code:
                return f
        raise AccessError(f"You are not configured for facility {code}.")

    def _lock(self, code: str) -> threading.Lock:
        with self._locks_guard:
            return self._locks.setdefault(code, threading.Lock())

    # ---------------------------------------------------------------- clock & schedule
    def clock(self, facility: dict, as_of: str | None = None) -> tuple[datetime, datetime]:
        """Return (now_utc, now_local). `as_of` (demo mode only) is a wall-clock time in the facility zone."""
        tz = tz_of(facility["timezone"])
        if config.DEMO_MODE and as_of:
            naive = datetime.fromisoformat(as_of)
            now_local = naive.replace(tzinfo=tz, second=0, microsecond=0)
            return now_local.astimezone(UTC), now_local
        now = utcnow()
        return now, now.astimezone(tz)

    def window(self, code: str, local_date: date) -> dict | None:
        row = self.repo.schedules().get(code, {}).get(local_date.isoweekday())
        if not row or row["no_asc"] or not row["start_time"] or not row["stop_time"]:
            return None
        return {"start": parse_hhmm(row["start_time"]), "stop": parse_hhmm(row["stop_time"])}

    @staticmethod
    def scheduled_mode(window: dict | None, now_local: datetime) -> str:
        if window and window["start"] <= now_local.time() < window["stop"]:
            return "ASC"
        return "OBL"

    # ---------------------------------------------------------------- views
    def _event_json(self, e: dict, tz) -> dict:
        eff = e["event_ts"].astimezone(tz)
        rec = e["recorded_at"].astimezone(tz)
        return {
            "id": e["event_id"],
            "action": e["action"],
            "label": ACTION_LABELS[e["action"]],
            "mode": e["mode"],
            "phase": e["phase"],
            "time": fmt_time(eff),
            "minute": eff.hour * 60 + eff.minute,
            "recorded": fmt_time(rec),
            "user_name": e["user_name"],
            "user_email": e["user_email"],
            "scheduled_mode": e["scheduled_mode"],
            "is_backfill": bool(e["is_backfill"]),
            "exception_prompt": e["exception_prompt"],
            "exception_response": e["exception_response"],
        }

    def _intervals(self, events: list[dict], tz, now_local: datetime) -> list[dict]:
        open_: dict[str, dict] = {}
        out: list[dict] = []
        now_min = now_local.hour * 60 + now_local.minute
        for e in sorted(events, key=lambda x: x["seq"]):
            m = e["mode"]
            if e["phase"] == "BEG":
                open_[m] = e
            elif m in open_:
                b = open_.pop(m)
                out.append(self._interval(b, e["event_ts"], tz, now_min, closed=True))
        for b in open_.values():
            out.append(self._interval(b, None, tz, now_min, closed=False))
        out.sort(key=lambda i: i["start_min"])
        return out

    @staticmethod
    def _interval(b: dict, end_ts, tz, now_min: int, closed: bool) -> dict:
        s = b["event_ts"].astimezone(tz)
        start_min = s.hour * 60 + s.minute
        if closed:
            e = end_ts.astimezone(tz)
            end_min = e.hour * 60 + e.minute
            end_label = fmt_time(e)
        else:
            end_min, end_label = now_min, None
        return {
            "mode": b["mode"],
            "start": fmt_time(s),
            "end": end_label,
            "start_min": start_min,
            "end_min": max(end_min, start_min),
            "open": not closed,
            "duration_min": max(end_min - start_min, 0),
            "exception": bool(b["exception_prompt"]),
            "backfill": bool(b["is_backfill"]),
        }

    def _action_hints(self, sched: str, prev: str, signed_off: bool) -> dict:
        out = {}
        for a in rules.ACTIONS:
            r = rules.lookup(a, sched, prev)
            hint = "locked" if signed_off else {"write": "ready", "confirm": "confirm", "abort": "blocked"}[r.kind]
            out[a] = {"hint": hint, "rule_id": r.id}
        return out

    def state(self, principal: dict, code: str, as_of: str | None = None) -> dict:
        fac = self._facility_for(principal, code)
        now_utc, now_local = self.clock(fac, as_of)
        events, signoff = self._load_day(code, now_local.date(), self._until(as_of, now_utc))
        return self._state_from(fac, now_local, events, signoff, as_of)

    def _state_from(self, fac: dict, now_local: datetime, events: list[dict], signoff: dict | None, as_of: str | None) -> dict:
        code = fac["facility_code"]
        tz = tz_of(fac["timezone"])
        day = now_local.date()
        window = self.window(code, day)
        sched = self.scheduled_mode(window, now_local)
        prev = events[-1]["action"] if events else "none"
        open_mode = rules.mode_of(prev) if prev.endswith("BEG") else None
        since = None
        if open_mode:
            since = events[-1]["event_ts"].astimezone(tz)

        blockers: list[str] = []
        if not fac["can_signoff"]:
            blockers.append("You do not hold the sign-off role for this facility.")
        if signoff:
            blockers.append("Today is already signed off.")
        if open_mode:
            blockers.append(f"{open_mode} mode is open. Click {open_mode} End first.")

        return {
            "facility": {"code": code, "name": fac["facility_name"], "timezone": fac["timezone"]},
            "now": {
                "date": day.isoformat(),
                "dow": DOW_NAMES[day.weekday()],
                "date_label": f"{DOW_NAMES[day.weekday()]}, {day.strftime('%B')} {day.day}, {day.year}",
                "time": fmt_time(now_local),
                "minute": now_local.hour * 60 + now_local.minute,
                "iso_local": now_local.strftime("%Y-%m-%dT%H:%M"),
                "simulated": bool(config.DEMO_MODE and as_of),
            },
            "schedule": {
                "has_asc": window is not None,
                "label": _label(window),
                "start_min": minutes(window["start"]) if window else None,
                "stop_min": minutes(window["stop"]) if window else None,
            },
            "scheduled_mode": sched,
            "current": {
                "mode": open_mode,
                "since": fmt_time(since) if since else None,
                "since_min": (since.hour * 60 + since.minute) if since else None,
                "since_iso": since.isoformat() if since else None,
            },
            "previous_click": prev,
            "events": [self._event_json(e, tz) for e in events],
            "intervals": self._intervals(events, tz, now_local),
            "signoff": self._signoff_json(signoff, tz) if signoff else None,
            "can_signoff": fac["can_signoff"],
            "signoff_blockers": blockers,
            "actions": self._action_hints(sched, prev, signoff is not None),
            "exception_count": sum(1 for e in events if e["exception_prompt"]),
        }

    @staticmethod
    def _signoff_json(s: dict, tz) -> dict:
        return {
            "by": s["signed_by_name"],
            "by_email": s["signed_by"],
            "at": fmt_time(s["signed_at"].astimezone(tz)),
            "comment": s["comment"] or "",
            "published_schedule": s["published_schedule"],
            "exception_count": int(s["exception_count"] or 0),
        }

    # ---------------------------------------------------------------- actions
    def _since_labels(self, window, fac, now_local: datetime) -> tuple[datetime, datetime]:
        """Backfill start times: (sinceASC for OBL, begASC for ASC)."""
        tz = now_local.tzinfo
        day = now_local.date()
        open_t = parse_hhmm(fac.get("open_time") or config.DEFAULT_OPEN_TIME)
        open_dt = local_dt(day, open_t, tz)
        since_obl = open_dt
        beg_asc = open_dt
        if window:
            beg_asc = local_dt(day, window["start"], tz)
            stop_dt = local_dt(day, window["stop"], tz)
            if now_local >= stop_dt:
                since_obl = stop_dt
        return min(since_obl, now_local), min(beg_asc, now_local)

    def perform_action(
        self,
        principal: dict,
        code: str,
        action: str,
        confirmed: bool = False,
        explanation: str | None = None,
        as_of: str | None = None,
    ) -> dict:
        if action not in rules.ACTIONS:
            raise ValueError(f"Unknown action {action}")
        fac = self._facility_for(principal, code)
        with self._lock(code):
            now_utc, now_local = self.clock(fac, as_of)
            day = now_local.date()
            events, existing_signoff = self._load_day(code, day, self._until(as_of, now_utc))
            if existing_signoff:
                return self._abort(None, "Today has already been signed off. No further mode changes can be recorded.")
            window = self.window(code, day)
            sched = self.scheduled_mode(window, now_local)
            prev = events[-1]["action"] if events else "none"
            rule = rules.lookup(action, sched, prev)
            since_obl, beg_asc = self._since_labels(window, fac, now_local)
            message = None
            if rule.message:
                message = rule.message.replace("{sinceASC}", fmt_time(since_obl)).replace("{begASC}", fmt_time(beg_asc))

            if rule.aborts:
                return self._abort(rule, message)

            if rule.needs_confirmation:
                if not confirmed:
                    return self._confirm(rule, message)
                if rule.requires_explanation and len((explanation or "").strip()) < config.MIN_EXPLANATION_CHARS:
                    return self._confirm(rule, message, error="An explanation is required to continue.")

            rows = self._build_events(principal, fac, rule, now_utc, now_local, since_obl, beg_asc, sched, explanation)
            futures = [self._pool.submit(self.repo.add_events, rows)]
            notified = False
            if rule.email:
                note = self._notification(principal, fac, rule, rows[-1], now_utc, sched, explanation)
                futures.append(self._pool.submit(self.repo.add_notifications, [note]))
                notified = True
            for f in futures:
                f.result()
            ok_msg = self._ok_message(rule, rows, fac, notified)
            new_state = self._state_from(fac, now_local, sorted(events + rows, key=lambda e: e["seq"]), None, as_of)

        return {
            "status": "ok",
            "message": ok_msg,
            "rule": self._rule_ref(rule),
            "notified": notified,
            "state": new_state,
        }

    def _build_events(self, principal, fac, rule, now_utc, now_local, since_obl, beg_asc, sched, explanation) -> list[dict]:
        base_seq = time.time_ns() // 1000
        rows = []
        for i, act in enumerate(rule.writes):
            eff = now_utc
            if rule.is_backfill and i == 0:
                eff = (since_obl if rules.mode_of(act) == "OBL" else beg_asc).astimezone(UTC)
            last = i == len(rule.writes) - 1
            rows.append(
                {
                    "event_id": str(uuid.uuid4()),
                    "seq": base_seq + i,
                    "facility_code": fac["facility_code"],
                    "local_date": now_local.date().isoformat(),
                    "action": act,
                    "mode": rules.mode_of(act),
                    "phase": rules.phase_of(act),
                    "event_ts": eff,
                    "recorded_at": now_utc,
                    "user_email": principal["email"],
                    "user_name": principal["name"],
                    "scheduled_mode": sched,
                    "is_backfill": rule.is_backfill,
                    "exception_prompt": rule.exception_prompt if (last and rule.requires_explanation) else None,
                    "exception_response": (explanation or "").strip() if (last and rule.requires_explanation) else None,
                }
            )
        return rows

    def _notification(self, principal, fac, rule, event, now_utc, sched, explanation) -> dict:
        recipients = [c["contact_email"] for c in self.repo.contacts(fac["facility_code"])]
        code = fac["facility_code"]
        return {
            "notification_id": str(uuid.uuid4()),
            "created_at": now_utc,
            "facility_code": code,
            "local_date": event["local_date"],
            "kind": "MODE_EXCEPTION",
            "subject": f"[{code}] Mode exception: {ACTION_LABELS[event['action']]} while scheduled {sched}",
            "body": (
                f"{principal['name']} recorded {ACTION_LABELS[event['action']]} at {fac['facility_name']} "
                f"while the default schedule called for {sched} mode. Reason given: {(explanation or '').strip()}"
            ),
            "recipients": ", ".join(sorted(set(recipients))),
            "triggered_by": principal["email"],
            "status": "SIMULATED" if config.DEMO_MODE else "PENDING",
        }

    @staticmethod
    def _ok_message(rule, rows, fac, notified) -> str:
        tz = tz_of(fac["timezone"])
        if rule.is_backfill:
            a = rows[0]["event_ts"].astimezone(tz)
            b = rows[1]["event_ts"].astimezone(tz)
            msg = f"{rows[0]['mode']} mode recorded from {fmt_time(a)} to {fmt_time(b)}."
        else:
            e = rows[0]["event_ts"].astimezone(tz)
            msg = f"{ACTION_LABELS[rows[0]['action']]} recorded at {fmt_time(e)}."
        if notified:
            msg += " Management has been notified."
        return msg

    @staticmethod
    def _rule_ref(rule) -> dict | None:
        if rule is None:
            return None
        return {"id": rule.id, "key": f"{rule.action} | scheduled {rule.scheduled} | previous {rule.previous}"}

    def _abort(self, rule, message) -> dict:
        return {"status": "abort", "message": message, "rule": self._rule_ref(rule)}

    def _confirm(self, rule, message, error: str | None = None) -> dict:
        return {
            "status": "confirm",
            "message": message,
            "rule": self._rule_ref(rule),
            "allow_cancel": rule.allow_cancel,
            "requires_explanation": rule.requires_explanation,
            "explanation_prompt": rule.exception_prompt if rule.requires_explanation else None,
            "notify": rule.email,
            "error": error,
        }

    # ---------------------------------------------------------------- sign-off
    def perform_signoff(
        self,
        principal: dict,
        code: str,
        comment: str | None,
        confirmed: bool = False,
        as_of: str | None = None,
    ) -> dict:
        fac = self._facility_for(principal, code)
        tz = tz_of(fac["timezone"])
        with self._lock(code):
            now_utc, now_local = self.clock(fac, as_of)
            day = now_local.date()
            if not fac["can_signoff"]:
                return {
                    "status": "abort",
                    "reason": "permission",
                    "message": (
                        f"{principal['name']} is not on the sign-off list for {code}. "
                        "Ask a clinic manager to sign off, or request the sign-off role."
                    ),
                    "rule": None,
                }
            events, existing = self._load_day(code, day, self._until(as_of, now_utc))
            if existing:
                return self._abort(None, "Today has already been signed off.")
            if events and events[-1]["phase"] == "BEG":
                mode = events[-1]["mode"]
                return self._abort(
                    None, f"Sign-off is not allowed while {mode} is open. Click {mode} End before signing off."
                )
            if not events and not confirmed:
                return {
                    "status": "confirm",
                    "message": "No OBL or ASC activity has been recorded today. Sign off anyway?",
                    "rule": None,
                    "allow_cancel": True,
                    "requires_explanation": False,
                    "explanation_prompt": None,
                    "notify": False,
                    "error": None,
                }
            window = self.window(code, day)
            row = {
                "facility_code": code,
                "local_date": day.isoformat(),
                "signed_by": principal["email"],
                "signed_by_name": principal["name"],
                "signed_at": now_utc,
                "comment": (comment or "").strip(),
                "published_schedule": _label(window),
                "exception_count": sum(1 for e in events if e["exception_prompt"]),
            }
            self.repo.add_signoff(row)
            new_state = self._state_from(fac, now_local, events, row, as_of)
        return {
            "status": "ok",
            "message": f"Day signed off at {fmt_time(now_utc.astimezone(tz))}. Thank you, {principal['name'].split()[0]}.",
            "rule": None,
            "state": new_state,
        }

    # ---------------------------------------------------------------- board & reports
    def board(self, principal: dict, as_of: str | None = None) -> dict:
        facs = principal["facilities"]
        by_date: dict[date, list[dict]] = {}
        clocks: dict[str, tuple[datetime, datetime]] = {}
        for f in facs:
            clocks[f["facility_code"]] = self.clock(f, as_of)
            by_date.setdefault(clocks[f["facility_code"]][1].date(), []).append(f)

        all_codes = [f["facility_code"] for f in facs]
        today_min = min(by_date)
        since = today_min - timedelta(days=13)
        ev_futs, so_futs = [], []
        for d, group in by_date.items():
            codes = [g["facility_code"] for g in group]
            ev_futs.append(self._pool.submit(self.repo.events_multi, codes, d))
            so_futs.append(self._pool.submit(self.repo.signoffs_multi, codes, d))
        f_sum = self._pool.submit(self.repo.day_summaries, all_codes, since)
        f_recent = self._pool.submit(self.repo.recent_signoffs, all_codes, since)

        events: dict[str, list[dict]] = {}
        signoffs: dict[str, dict] = {}
        for fut in ev_futs:
            for e in fut.result():
                events.setdefault(e["facility_code"], []).append(e)
        for fut in so_futs:
            for s_ in fut.result():
                signoffs[s_["facility_code"]] = s_
        summaries = f_sum.result()
        recent_sign = f_recent.result()

        if config.DEMO_MODE and as_of:
            # A simulated clock must not show activity that "has not happened yet".
            for code in list(events):
                events[code] = [e for e in events[code] if e["event_ts"] <= clocks[code][0]]
            for code in list(signoffs):
                if signoffs[code]["signed_at"] > clocks[code][0]:
                    del signoffs[code]
        sum_idx = {(s["facility_code"], s["local_date"]): s for s in summaries}
        sign_idx = {(s["facility_code"], s["local_date"]) for s in recent_sign}

        rows = []
        for f in facs:
            code = f["facility_code"]
            tz = tz_of(f["timezone"])
            now_utc, now_local = clocks[code]
            day = now_local.date()
            window = self.window(code, day)
            sched = self.scheduled_mode(window, now_local)
            evs = events.get(code, [])
            so = signoffs.get(code)
            last = evs[-1] if evs else None
            open_mode = last["mode"] if last and last["phase"] == "BEG" else None
            if so:
                status = "SIGNED_OFF"
            elif open_mode:
                status = "MODE_OPEN"
            elif evs:
                status = "AWAITING_SIGNOFF"
            else:
                status = "NO_ACTIVITY"
            history = []
            for back in range(13, -1, -1):
                d = day - timedelta(days=back)
                key = (code, d.isoformat())
                s = sum_idx.get(key)
                if back == 0:
                    state = {"SIGNED_OFF": "signed", "MODE_OPEN": "open", "AWAITING_SIGNOFF": "pending", "NO_ACTIVITY": "none"}[status]
                    exc = sum(1 for e in evs if e["exception_prompt"])
                elif not s:
                    state, exc = "none", 0
                else:
                    state = "signed" if key in sign_idx else "missed"
                    exc = int(s["exception_count"] or 0)
                history.append({"date": d.isoformat(), "state": state, "exceptions": exc, "dow": d.strftime("%a")})
            rows.append(
                {
                    "code": code,
                    "name": f["facility_name"],
                    "timezone": f["timezone"],
                    "local_time": fmt_time(now_local),
                    "scheduled_mode": sched,
                    "schedule": _label(window),
                    "status": status,
                    "current_mode": open_mode,
                    "since": fmt_time(last["event_ts"].astimezone(tz)) if open_mode else None,
                    "event_count": len(evs),
                    "exception_count": sum(1 for e in evs if e["exception_prompt"]),
                    "signed_by": so["signed_by_name"] if so else None,
                    "signed_at": fmt_time(so["signed_at"].astimezone(tz)) if so else None,
                    "can_signoff": f["can_signoff"],
                    "history": history,
                }
            )
        return {
            "date_label": f"{DOW_NAMES[today_min.weekday()]}, {today_min.strftime('%B')} {today_min.day}, {today_min.year}",
            "facilities": rows,
        }

    def exceptions(self, principal: dict, code: str | None, days: int = 30, as_of: str | None = None) -> list[dict]:
        facs = principal["facilities"] if not code else [self._facility_for(principal, code)]
        codes = [f["facility_code"] for f in facs]
        by_code = {f["facility_code"]: f for f in facs}
        _, now_local = self.clock(facs[0], as_of)
        rows = self.repo.exceptions(codes, now_local.date() - timedelta(days=days))
        out = []
        for e in rows:
            tz = tz_of(by_code[e["facility_code"]]["timezone"])
            rec = e["recorded_at"].astimezone(tz)
            out.append(
                {
                    "id": e["event_id"],
                    "facility_code": e["facility_code"],
                    "facility_name": by_code[e["facility_code"]]["facility_name"],
                    "date": e["local_date"],
                    "time": fmt_time(rec),
                    "action": ACTION_LABELS[e["action"]],
                    "scheduled_mode": e["scheduled_mode"],
                    "user_name": e["user_name"],
                    "prompt": e["exception_prompt"],
                    "response": e["exception_response"],
                }
            )
        return out

    def notifications(self, principal: dict, code: str) -> list[dict]:
        fac = self._facility_for(principal, code)
        tz = tz_of(fac["timezone"])
        rows = self.repo.notifications([code], 20)
        return [
            {
                "id": n["notification_id"],
                "when": f"{n['local_date']} {fmt_time(n['created_at'].astimezone(tz))}",
                "subject": n["subject"],
                "body": n["body"],
                "recipients": [r.strip() for r in n["recipients"].split(",") if r.strip()],
                "status": n["status"],
            }
            for n in rows
        ]

    def reference(self, principal: dict) -> dict:
        schedules = self.repo.schedules()
        grid = []
        for f in principal["facilities"]:
            days = []
            for dow in range(1, 7):
                row = schedules.get(f["facility_code"], {}).get(dow)
                if not row or row["no_asc"]:
                    days.append(None)
                else:
                    days.append(
                        {
                            "start": fmt_hhmm(parse_hhmm(row["start_time"])),
                            "stop": fmt_hhmm(parse_hhmm(row["stop_time"])),
                        }
                    )
            grid.append({"code": f["facility_code"], "name": f["facility_name"], "days": days})
        contacts: dict[tuple, dict] = {}
        for f in principal["facilities"]:
            for c in self.repo.contacts(f["facility_code"]):
                contacts[(c["contact_email"], c["facility_code"])] = c
        return {
            "days": DOW_NAMES[:6],
            "schedule": grid,
            "rules": [r.to_dict() for r in rules.load_rules()],
            "contacts": sorted(contacts.values(), key=lambda c: (c["role"], c["facility_code"] or "")),
        }
