"""Mock data for the ASC/OBL tracker demo.

All names, e-mail addresses and facility names are fictional. The default schedule is the
one supplied by the customer (typo "09:30AM" normalised to "09:30").
Events are generated deterministically so every run of the seed script looks the same.
"""
from __future__ import annotations

import random
import uuid
from datetime import date, datetime, timedelta
from typing import Any

from . import rules
from .timeutil import UTC, fmt_hhmm, local_dt, parse_hhmm, tz_of

HISTORY_DAYS = 21

# code, display name, timezone
FACILITIES = [
    ("NE", "NE Region Clinic", "America/New_York"),
    ("NW", "NW Region Clinic", "America/Chicago"),
    ("CE", "CE Region Clinic", "America/Chicago"),
    ("MA", "MA Region Clinic", "America/New_York"),
    ("SW", "SW Region Clinic", "America/Phoenix"),
    ("SE", "SE Region Clinic", "America/New_York"),
    ("CW", "CW Region Clinic", "America/Chicago"),
    ("AK", "AK Region Clinic", "America/New_York"),
    ("ZZ", "ZZ Training Clinic", "America/Chicago"),
]

_W = ("07:00", "15:30")
_M = ("09:30", "15:30")
_N = None  # NO-ASC

# Monday..Saturday ; Sunday is always NO-ASC (not in the customer table).
DEFAULT_SCHEDULE: dict[str, list[tuple[str, str] | None]] = {
    "NE": [_M, _M, _W, _M, _W, _N],
    "NW": [_N, _M, _M, _N, _M, _N],
    "CE": [_W, _W, _W, _W, _W, _N],
    "MA": [_M, ("14:00", "16:00"), ("07:30", "14:00"), ("09:30", "16:00"), ("13:00", "16:00"), _N],
    "SW": [_N, ("09:00", "17:00"), _N, ("09:00", "17:00"), _N, _N],
    "SE": [_M, _M, _M, _M, _M, ("07:00", "17:00")],
    "CW": [_W, _W, _W, _W, _W, _N],
    "AK": [_W, _W, _W, _W, _W, _N],
    "ZZ": [_M, _M, ("08:30", "15:30"), _M, _M, ("07:00", "17:00")],
}

OPERATORS = [
    ("Jordan Lee", "jordan.lee"), ("Casey Morgan", "casey.morgan"), ("Riley Stone", "riley.stone"),
    ("Avery Brooks", "avery.brooks"), ("Taylor Quinn", "taylor.quinn"), ("Morgan Ellis", "morgan.ellis"),
    ("Sam Patel", "sam.patel"), ("Devon Hart", "devon.hart"), ("Skyler Nash", "skyler.nash"),
    ("Jamie Cruz", "jamie.cruz"), ("Peyton Wells", "peyton.wells"), ("Rowan Diaz", "rowan.diaz"),
    ("Kai Bennett", "kai.bennett"), ("Logan Price", "logan.price"), ("Emery Ross", "emery.ross"),
    ("Harper Cole", "harper.cole"), ("Finley Gray", "finley.gray"), ("Drew Foster", "drew.foster"),
]
MANAGERS = {
    "NE": ("Marcus Reed", "marcus.reed"),
    "NW": ("Elena Rossi", "elena.rossi"),
    "CE": ("Tom Alvarez", "tom.alvarez"),
    "MA": ("Nia Johnson", "nia.johnson"),
    "SW": ("Owen Clarke", "owen.clarke"),
    "SE": ("Grace Kim", "grace.kim"),
    "CW": ("Priya Shah", "priya.shah"),
    "AK": ("Priya Shah", "priya.shah"),
    "ZZ": ("Training Admin", "training.admin"),
}
VP_OPS = ("Dana Whitfield", "dana.whitfield")
DOMAIN = "example.org"

EXCEPTION_REASONS = [
    "Surgeon out sick today. Cases rescheduled, running OBL schedule instead.",
    "Anesthesia coverage gap until late morning. Moved OBL cases up.",
    "Equipment sterilization delay in the procedure room. Switched to OBL block.",
    "Low ASC case volume today. Consolidated remaining cases into the OBL block.",
    "Payer authorization delays for scheduled ASC cases. OBL patients seen first.",
    "Power maintenance in ASC suite until noon. Operating as OBL meanwhile.",
]
SIGNOFF_COMMENTS = [
    "Morning huddle attended by clinic manager and charge RN.",
    "Huddle held at 6:55 AM. All staff present.",
    "No issues. Afternoon huddle completed.",
    "Huddle attended by clinic manager, scheduling lead and charge RN.",
    "Late start covered in exception notes.",
    "",
    "",
]


def _email(local: str) -> str:
    return f"{local}@{DOMAIN}"


def build_users(presenter_email: str, presenter_name: str = "Presenter") -> dict[str, list[dict[str, Any]]]:
    """Return app_user, user_facility_access and contact rows."""
    app_user: list[dict[str, Any]] = []
    access: list[dict[str, Any]] = []
    contacts: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add_user(email: str, name: str, role: str, persona: bool) -> None:
        if email in seen:
            return
        seen.add(email)
        app_user.append(
            {"user_email": email, "display_name": name, "role_label": role, "is_demo_persona": persona}
        )

    # Presenter (the person running the demo): everything, sign-off allowed.
    add_user(presenter_email, presenter_name, "Presenter (all facilities)", True)
    for i, (code, _, _) in enumerate(FACILITIES):
        access.append(
            {"user_email": presenter_email, "facility_code": code, "can_signoff": True, "is_default": code == "CW"}
        )

    # VP Ops: sees every facility, cannot sign off.
    vp_email = _email(VP_OPS[1])
    add_user(vp_email, VP_OPS[0], "VP Ops", True)
    contacts.append(
        {"role": "VP_OPS", "contact_name": VP_OPS[0], "contact_email": vp_email, "facility_code": None}
    )
    for code, _, _ in FACILITIES:
        access.append(
            {"user_email": vp_email, "facility_code": code, "can_signoff": False, "is_default": code == "CW"}
        )

    # Clinic managers (sign-off role) + contacts.
    for code, _, _ in FACILITIES:
        name, local = MANAGERS[code]
        email = _email(local)
        add_user(email, name, "Clinic Manager", name == "Priya Shah")
        contacts.append(
            {"role": "CLINIC_MANAGER", "contact_name": name, "contact_email": email, "facility_code": code}
        )
    mgr_codes: dict[str, list[str]] = {}
    for code, _, _ in FACILITIES:
        mgr_codes.setdefault(MANAGERS[code][1], []).append(code)
    for local, codes in mgr_codes.items():
        for j, code in enumerate(codes):
            access.append(
                {"user_email": _email(local), "facility_code": code, "can_signoff": True, "is_default": j == 0}
            )

    # Operators: two per facility, no sign-off. Jordan Lee is the CW demo operator.
    for idx, (code, _, _) in enumerate(FACILITIES):
        for k in range(2):
            name, local = OPERATORS[(idx * 2 + k) % len(OPERATORS)]
            email = _email(local)
            add_user(email, name, "Operator", k == 0 and code in ("CW", "NE"))
            access.append({"user_email": email, "facility_code": code, "can_signoff": False, "is_default": True})
    return {"app_user": app_user, "user_facility_access": access, "contact": contacts}


def build_reference(presenter_email: str, presenter_name: str = "Presenter") -> dict[str, list[dict[str, Any]]]:
    facilities = [
        {"facility_code": c, "facility_name": n, "timezone": tz, "open_time": "07:00", "active": True}
        for c, n, tz in FACILITIES
    ]
    schedule: list[dict[str, Any]] = []
    for code, days in DEFAULT_SCHEDULE.items():
        for dow in range(1, 8):
            window = days[dow - 1] if dow <= 6 else None
            schedule.append(
                {
                    "facility_code": code,
                    "day_of_week": dow,
                    "no_asc": window is None,
                    "start_time": window[0] if window else None,
                    "stop_time": window[1] if window else None,
                }
            )
    out = {"facility": facilities, "facility_schedule": schedule}
    out.update(build_users(presenter_email, presenter_name))
    return out


def _window(code: str, day: date) -> tuple[str, str] | None:
    dow = day.isoweekday()
    if dow == 7:
        return None
    return DEFAULT_SCHEDULE[code][dow - 1]


def _recipients(code: str) -> str:
    return ", ".join([_email(VP_OPS[1]), _email(MANAGERS[code][1])])


def build_history(
    reference: dict[str, list[dict[str, Any]]],
    today: date | None = None,
    now_utc: datetime | None = None,
    days: int = HISTORY_DAYS,
    clean_today_for: tuple[str, ...] = ("CW",),
) -> dict[str, list[dict[str, Any]]]:
    """Generate mode events, daily sign-offs and notification outbox rows.

    `clean_today_for` leaves today empty for the demo facility so the presenter starts from a blank day.
    """
    now_utc = now_utc or datetime.now(UTC)
    tz_by_code = {f["facility_code"]: tz_of(f["timezone"]) for f in reference["facility"]}
    users_by_name = {u["user_email"]: u for u in reference["app_user"]}
    ops_by_fac: dict[str, list[str]] = {}
    mgr_by_fac: dict[str, list[str]] = {}
    for a in reference["user_facility_access"]:
        u = users_by_name[a["user_email"]]
        if u["role_label"] == "Operator":
            ops_by_fac.setdefault(a["facility_code"], []).append(a["user_email"])
        elif u["role_label"] == "Clinic Manager":
            mgr_by_fac.setdefault(a["facility_code"], []).append(a["user_email"])

    events: list[dict[str, Any]] = []
    signoffs: list[dict[str, Any]] = []
    notifications: list[dict[str, Any]] = []
    seq_counter = [0]

    def emit(code, day, action, when_local, user, scheduled, exc_prompt=None, exc_reply=None, rng=None):
        when_utc = when_local.astimezone(UTC)
        if when_utc > now_utc:
            return False
        recorded = when_utc + timedelta(seconds=(rng.randint(2, 40) if rng else 5))
        seq_counter[0] += 1
        seq = int(recorded.timestamp() * 1_000_000) + seq_counter[0]
        events.append(
            {
                "event_id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{code}-{day}-{seq}")),
                "seq": seq,
                "facility_code": code,
                "local_date": day.isoformat(),
                "action": action,
                "mode": rules.mode_of(action),
                "phase": rules.phase_of(action),
                "event_ts": when_utc,
                "recorded_at": recorded,
                "user_email": user,
                "user_name": users_by_name[user]["display_name"],
                "scheduled_mode": scheduled,
                "is_backfill": False,
                "exception_prompt": exc_prompt,
                "exception_response": exc_reply,
            }
        )
        if exc_prompt:
            notifications.append(
                {
                    "notification_id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"n-{code}-{day}-{seq}")),
                    "created_at": recorded,
                    "facility_code": code,
                    "local_date": day.isoformat(),
                    "kind": "MODE_EXCEPTION",
                    "subject": f"[{code}] Mode exception: {action} while scheduled {scheduled}",
                    "body": f"{users_by_name[user]['display_name']} recorded {action} at {code}. Reason: {exc_reply}",
                    "recipients": _recipients(code),
                    "triggered_by": user,
                    "status": "SIMULATED",
                }
            )
        return True

    end_day = today or datetime.now(UTC).astimezone(tz_by_code["CW"]).date()
    for code, _, _ in FACILITIES:
        tz = tz_by_code[code]
        for d_off in range(days, -1, -1):
            day = end_day - timedelta(days=d_off)
            if day.isoweekday() == 7:
                continue
            if day == end_day and code in clean_today_for:
                continue
            window = _window(code, day)
            if window is None and day.isoweekday() == 6:
                continue  # closed on NO-ASC Saturdays
            rng = random.Random(f"{code}-{day.isoformat()}")
            operators = ops_by_fac.get(code, [])
            op = operators[rng.randrange(len(operators))] if operators else mgr_by_fac[code][0]
            op2 = operators[rng.randrange(len(operators))] if operators else op
            mgr = mgr_by_fac[code][0]
            open_t = parse_hhmm("07:00")
            close_t = parse_hhmm("17:00")
            if window:
                stop_t = parse_hhmm(window[1])
                if stop_t.hour >= 16:
                    close_t = parse_hhmm("18:00")
            jit = lambda lo=0, hi=12: timedelta(minutes=rng.randint(lo, hi))  # noqa: E731
            at = lambda t: local_dt(day, t, tz)  # noqa: E731

            def sched_at(dt_local):
                if not window:
                    return "OBL"
                s, e = parse_hhmm(window[0]), parse_hhmm(window[1])
                return "ASC" if s <= dt_local.time() < e else "OBL"

            if window is None:
                # OBL all day
                t1 = at(open_t) + jit(-5, 10)
                t2 = at(close_t) + jit(-10, 25)
                emit(code, day, "OBL-BEG", t1, op, sched_at(t1), rng=rng)
                emit(code, day, "OBL-END", t2, op2, sched_at(t2), rng=rng)
            else:
                s_t, e_t = parse_hhmm(window[0]), parse_hhmm(window[1])
                roll = rng.random()
                exception_day = roll < 0.16
                variant = rng.choice(["a", "b"])
                reason = EXCEPTION_REASONS[rng.randrange(len(EXCEPTION_REASONS))]
                pre_gap = (s_t.hour * 60 + s_t.minute) - (open_t.hour * 60) >= 60
                if pre_gap:
                    t = at(open_t) + jit(-5, 10)
                    emit(code, day, "OBL-BEG", t, op, sched_at(t), rng=rng)
                    if exception_day and variant == "b":
                        # OBL keeps running into the ASC window: ending it is the exception.
                        t_end = at(s_t) + timedelta(minutes=rng.randint(45, 110))
                        emit(
                            code, day, "OBL-END", t_end, op, "ASC",
                            "Explain why clinic is operating as an OBL during the ASC Schedule, then click OK.",
                            reason, rng,
                        )
                        t_asc = t_end + jit(2, 8)
                    else:
                        t_end = at(s_t) - timedelta(minutes=rng.randint(2, 15))
                        emit(code, day, "OBL-END", t_end, op, "OBL", rng=rng)
                        t_asc = max(at(s_t) + jit(-4, 10), t_end + timedelta(minutes=2))
                else:
                    t_asc = at(s_t) + jit(-4, 10)
                t_asc_end = at(e_t) + jit(-8, 14)
                if exception_day and variant == "a":
                    # ASC ends early, then OBL starts while still scheduled ASC.
                    t_asc_end = max(
                        at(e_t) - timedelta(minutes=rng.randint(75, 150)), t_asc + timedelta(minutes=30)
                    )
                    emit(code, day, "ASC-BEG", t_asc, op, sched_at(t_asc), rng=rng)
                    emit(code, day, "ASC-END", t_asc_end, op2, "ASC", rng=rng)
                    t_o = t_asc_end + jit(3, 10)
                    emit(
                        code, day, "OBL-BEG", t_o, op2, "ASC",
                        "Explain why switching to OBL mode when scheduled to be in ASC mode, then click OK.",
                        reason, rng,
                    )
                    t_o_end = at(e_t) + timedelta(minutes=rng.randint(20, 80))
                    emit(code, day, "OBL-END", t_o_end, op2, "OBL", rng=rng)
                else:
                    emit(code, day, "ASC-BEG", t_asc, op, sched_at(t_asc), rng=rng)
                    emit(code, day, "ASC-END", t_asc_end, op2, sched_at(t_asc_end), rng=rng)
                    if rng.random() < 0.55 and close_t.hour * 60 - e_t.hour * 60 >= 60:
                        t_o = t_asc_end + jit(5, 20)
                        t_o_end = at(close_t) + jit(-10, 20)
                        emit(code, day, "OBL-BEG", t_o, op2, sched_at(t_o), rng=rng)
                        emit(code, day, "OBL-END", t_o_end, op2, sched_at(t_o_end), rng=rng)

            # Daily sign-off at ~15 minutes after close, ~92% of past days.
            sign_dt = at(close_t) + timedelta(minutes=rng.randint(12, 40))
            is_today = day == end_day
            skip = (not is_today) and rng.random() > 0.93
            if sign_dt.astimezone(UTC) <= now_utc and not skip:
                day_events = [e for e in events if e["facility_code"] == code and e["local_date"] == day.isoformat()]
                last_open = day_events and day_events[-1]["phase"] == "BEG"
                if day_events and not last_open:
                    label = "NO-ASC" if not window else f"{fmt_hhmm(parse_hhmm(window[0]))} - {fmt_hhmm(parse_hhmm(window[1]))}"
                    signoffs.append(
                        {
                            "facility_code": code,
                            "local_date": day.isoformat(),
                            "signed_by": mgr,
                            "signed_by_name": users_by_name[mgr]["display_name"],
                            "signed_at": sign_dt.astimezone(UTC),
                            "comment": rng.choice(SIGNOFF_COMMENTS),
                            "published_schedule": label,
                            "exception_count": sum(1 for e in day_events if e["exception_prompt"]),
                        }
                    )
    events.sort(key=lambda e: e["seq"])
    return {"mode_event": events, "daily_signoff": signoffs, "notification_outbox": notifications}
