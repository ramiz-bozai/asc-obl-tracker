"""End-to-end walk through the service using the in-memory store.

Facility CW, Monday 2026-11-30: ASC window 07:00 - 15:30 (America/Chicago).
"""
import pytest

from server import config
from server.repo_memory import MemoryRepo
from server.service import Tracker

MON = "2026-11-30"


@pytest.fixture()
def env(monkeypatch):
    monkeypatch.setattr(config, "DEMO_MODE", True)
    repo = MemoryRepo(presenter_email="presenter@example.org", with_history=False)
    t = Tracker(repo)
    return t, t.principal("presenter@example.org"), t.principal("kai.bennett@example.org")


def at(hhmm):
    return f"{MON}T{hhmm}"


def click(t, p, action, hhmm, **kw):
    return t.perform_action(p, "CW", action, as_of=at(hhmm), **kw)


def test_operator_has_only_their_facility(env):
    _, _, operator = env
    assert [f["facility_code"] for f in operator["facilities"]] == ["CW"]
    assert operator["facilities"][0]["can_signoff"] is False


def test_happy_path_asc_day_then_signoff(env):
    t, p, _ = env
    assert click(t, p, "ASC-BEG", "07:02")["status"] == "ok"
    assert click(t, p, "ASC-END", "15:35")["status"] == "ok"
    out = t.perform_signoff(p, "CW", "huddle done", as_of=at("16:00"))
    assert out["status"] == "ok"
    st = t.state(p, "CW", at("16:05"))
    assert st["signoff"]["by"] == "Presenter"
    assert [i["mode"] for i in st["intervals"]] == ["ASC"]


def test_double_begin_and_cross_mode_are_blocked(env):
    t, p, _ = env
    click(t, p, "ASC-BEG", "07:02")
    assert click(t, p, "ASC-BEG", "07:05")["status"] == "abort"
    r = click(t, p, "OBL-BEG", "07:06")
    assert r["status"] == "abort" and "ASC End" in r["message"]


def test_obl_during_asc_schedule_requires_explanation_and_notifies(env):
    t, p, _ = env
    first = click(t, p, "OBL-BEG", "10:00")
    assert first["status"] == "confirm" and first["requires_explanation"] and first["allow_cancel"]
    blank = click(t, p, "OBL-BEG", "10:00", confirmed=True, explanation=" ")
    assert blank["status"] == "confirm" and blank["error"]
    done = click(t, p, "OBL-BEG", "10:00", confirmed=True, explanation="Surgeon out sick, cases moved.")
    assert done["status"] == "ok" and done["notified"]
    notes = t.notifications(p, "CW")
    assert len(notes) == 1 and "dana.whitfield@example.org" in notes[0]["recipients"]
    assert notes[0]["status"] == "SIMULATED"
    ex = t.exceptions(p, "CW", as_of=at("11:00"))
    assert ex[0]["response"].startswith("Surgeon")


def test_backfill_asc_end_with_no_prior_click(env):
    t, p, _ = env
    first = click(t, p, "ASC-END", "11:30")
    assert first["status"] == "confirm" and "7:00 AM" in first["message"]
    done = click(t, p, "ASC-END", "11:30", confirmed=True)
    assert done["status"] == "ok" and "7:00 AM to 11:30 AM" in done["message"]
    st = done["state"]
    assert st["intervals"][0]["start"] == "7:00 AM" and st["intervals"][0]["end"] == "11:30 AM"
    assert all(e["is_backfill"] for e in st["events"])


def test_signoff_requires_permission(env):
    t, _, operator = env
    out = t.perform_signoff(operator, "CW", "", as_of=at("16:00"))
    assert out["status"] == "abort" and out["reason"] == "permission"


def test_signoff_blocked_while_mode_open(env):
    t, p, _ = env
    click(t, p, "ASC-BEG", "07:00")
    out = t.perform_signoff(p, "CW", "", as_of=at("16:00"))
    assert out["status"] == "abort" and "ASC" in out["message"]


def test_signoff_with_no_activity_asks_confirmation(env):
    t, p, _ = env
    out = t.perform_signoff(p, "CW", "", as_of=at("16:00"))
    assert out["status"] == "confirm"
    assert t.perform_signoff(p, "CW", "", confirmed=True, as_of=at("16:00"))["status"] == "ok"


def test_day_locked_after_signoff(env):
    t, p, _ = env
    click(t, p, "ASC-BEG", "07:00")
    click(t, p, "ASC-END", "15:30")
    t.perform_signoff(p, "CW", "", as_of=at("16:00"))
    r = click(t, p, "OBL-BEG", "16:05")
    assert r["status"] == "abort" and "signed off" in r["message"]


def test_cannot_touch_unassigned_facility(env):
    t, _, operator = env
    from server.service import AccessError

    with pytest.raises(AccessError):
        t.state(operator, "NE")


def test_board_and_reference(env):
    t, p, _ = env
    board = t.board(p, at("10:00"))
    assert len(board["facilities"]) == 9
    ref = t.reference(p)
    assert len(ref["rules"]) == 40 and ref["days"][0] == "Monday"
