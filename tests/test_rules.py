from server import rules


def test_table_covers_every_combination_exactly_once():
    all_rules = rules.load_rules()
    keys = {(r.action, r.scheduled, r.previous) for r in all_rules}
    expected = {(a, s, p) for a in rules.ACTIONS for s in rules.SCHEDULED for p in rules.PREVIOUS}
    assert len(all_rules) == 40
    assert keys == expected


def test_abort_rows_never_write_and_write_rows_never_abort():
    for r in rules.load_rules():
        assert r.aborts == (r.exception_prompt == "pleaseAbort"), r.id
        if r.aborts:
            assert r.message and not r.email


def test_begin_while_other_mode_open_aborts():
    assert rules.lookup("OBL-BEG", "OBL", "ASC-BEG").aborts
    assert rules.lookup("ASC-BEG", "ASC", "OBL-BEG").aborts
    assert "ASC End" in rules.lookup("OBL-BEG", "OBL", "ASC-BEG").message


def test_begin_while_same_mode_open_aborts():
    for sched in rules.SCHEDULED:
        assert rules.lookup("OBL-BEG", sched, "OBL-BEG").aborts
        assert rules.lookup("ASC-BEG", sched, "ASC-BEG").aborts


def test_obl_begin_during_asc_schedule_needs_explanation_and_emails():
    for prev in ("none", "OBL-END", "ASC-END"):
        r = rules.lookup("OBL-BEG", "ASC", prev)
        assert r.kind == "confirm" and r.requires_explanation and r.allow_cancel and r.email
        assert r.writes == ("OBL-BEG",)


def test_obl_end_during_asc_schedule_requires_explanation_without_cancel():
    r = rules.lookup("OBL-END", "ASC", "OBL-BEG")
    assert r.kind == "confirm" and r.requires_explanation and not r.allow_cancel and r.email


def test_backfill_rows():
    for sched in rules.SCHEDULED:
        r = rules.lookup("ASC-END", sched, "none")
        assert r.is_backfill and r.writes == ("ASC-BEG", "ASC-END") and r.allow_cancel
    r = rules.lookup("OBL-END", "OBL", "none")
    assert r.is_backfill and r.writes == ("OBL-BEG", "OBL-END")
    assert rules.lookup("OBL-END", "ASC", "none").aborts  # asymmetry from the legacy table


def test_plain_transitions_write_directly():
    assert rules.lookup("ASC-BEG", "OBL", "none").kind == "write"
    assert rules.lookup("ASC-END", "OBL", "ASC-BEG").kind == "write"
    assert rules.lookup("OBL-END", "OBL", "OBL-BEG").kind == "write"


def test_only_two_rule_groups_send_email():
    emailing = {(r.action, r.scheduled) for r in rules.load_rules() if r.email}
    assert emailing == {("OBL-BEG", "ASC"), ("OBL-END", "ASC")}
