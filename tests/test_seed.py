"""The mock history must itself obey the decision table (replay every day through the rules)."""
from collections import defaultdict
from datetime import datetime, timezone

from server import rules, seed


def test_seeded_history_replays_cleanly():
    ref = seed.build_reference("presenter@example.org")
    now = datetime(2026, 11, 30, 21, 0, tzinfo=timezone.utc)  # 3 PM Central
    hist = seed.build_history(ref, today=now.date(), now_utc=now)
    days = defaultdict(list)
    for e in hist["mode_event"]:
        days[(e["facility_code"], e["local_date"])].append(e)
    assert len(days) > 100
    exceptions = 0
    for (code, _), events in days.items():
        prev = "none"
        for e in sorted(events, key=lambda x: x["seq"]):
            rule = rules.lookup(e["action"], e["scheduled_mode"], prev)
            assert not rule.aborts, (code, e["action"], e["scheduled_mode"], prev, rule.id)
            assert rule.requires_explanation == bool(e["exception_prompt"]), (code, e["action"], prev)
            exceptions += bool(e["exception_prompt"])
            prev = e["action"]
    assert exceptions > 8


def test_demo_facility_starts_clean_today():
    ref = seed.build_reference("presenter@example.org")
    now = datetime(2026, 11, 30, 21, 0, tzinfo=timezone.utc)
    hist = seed.build_history(ref, today=now.date(), now_utc=now)
    assert not [e for e in hist["mode_event"] if e["facility_code"] == "CW" and e["local_date"] == "2026-11-30"]
    assert [e for e in hist["mode_event"] if e["facility_code"] == "NE" and e["local_date"] == "2026-11-30"]
