"""Data-driven decision table for the ASC/OBL tracker.

The legacy VBA app encoded 40 combinations of
(user action, scheduled mode, previous click of the day) as a lookup table.
We keep that table as data (decision_table.csv) so business owners can review it,
and so a single unit test can walk every row.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, asdict
from functools import lru_cache
from pathlib import Path

ACTIONS = ("OBL-BEG", "OBL-END", "ASC-BEG", "ASC-END")
PREVIOUS = ("none", "OBL-BEG", "OBL-END", "ASC-BEG", "ASC-END")
SCHEDULED = ("OBL", "ASC")

TABLE_PATH = Path(__file__).with_name("decision_table.csv")


def _none(value: str) -> str | None:
    value = (value or "").strip()
    return None if value.lower() == "none" else value


@dataclass(frozen=True)
class Rule:
    id: int
    action: str
    scheduled: str
    previous: str
    message: str | None
    popup: str | None  # vbOKOnly | vbOKCancel | None
    exception_prompt: str | None  # None, "pleaseAbort", or the text to ask the user
    email: bool
    writes: tuple[str, ...]  # e.g. ("OBL-BEG",) or ("ASC-BEG", "ASC-END"); empty = abort

    @property
    def aborts(self) -> bool:
        return not self.writes

    @property
    def is_backfill(self) -> bool:
        return len(self.writes) == 2

    @property
    def requires_explanation(self) -> bool:
        return bool(self.exception_prompt) and self.exception_prompt != "pleaseAbort"

    @property
    def needs_confirmation(self) -> bool:
        """True when the user must acknowledge a prompt before anything is written."""
        if self.aborts:
            return False
        return self.popup == "vbOKCancel" or self.requires_explanation

    @property
    def allow_cancel(self) -> bool:
        return self.popup == "vbOKCancel"

    @property
    def kind(self) -> str:
        if self.aborts:
            return "abort"
        if self.needs_confirmation:
            return "confirm"
        return "write"

    def to_dict(self) -> dict:
        d = asdict(self)
        d["writes"] = list(self.writes)
        d["kind"] = self.kind
        d["requires_explanation"] = self.requires_explanation
        d["allow_cancel"] = self.allow_cancel
        d["is_backfill"] = self.is_backfill
        return d


@lru_cache(maxsize=1)
def load_rules() -> tuple[Rule, ...]:
    rules: list[Rule] = []
    with TABLE_PATH.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh, delimiter="|"):
            writes_raw = _none(row["db_writes"])
            writes = tuple(w.strip() for w in writes_raw.split("&")) if writes_raw else ()
            rules.append(
                Rule(
                    id=int(row["id"]),
                    action=row["action"].strip(),
                    scheduled=row["scheduled"].strip(),
                    previous=row["previous"].strip(),
                    message=_none(row["message"]),
                    popup=_none(row["popup"]),
                    exception_prompt=_none(row["exception_prompt"]),
                    email=(row["email"].strip().lower() == "yes"),
                    writes=writes,
                )
            )
    return tuple(rules)


@lru_cache(maxsize=1)
def _index() -> dict[tuple[str, str, str], Rule]:
    return {(r.action, r.scheduled, r.previous): r for r in load_rules()}


def lookup(action: str, scheduled: str, previous: str) -> Rule:
    try:
        return _index()[(action, scheduled, previous)]
    except KeyError as exc:  # pragma: no cover - guarded by validation upstream
        raise ValueError(f"No rule for {(action, scheduled, previous)}") from exc


def mode_of(action: str) -> str:
    return action.split("-")[0]


def phase_of(action: str) -> str:
    return action.split("-")[1]
