"""What a test case is. Mistakes in a case are caught here, so they never look like an agent failure."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

SEVERITIES = ("critical", "major", "minor")

# a misspelled key would otherwise be a rule that nobody checks
ANSWER_KEYS = {"contains", "contains_any", "no_made_up_values"}
FAILURE_KEYS = {"tool", "error", "times"}


class CaseError(ValueError):
    """The case is written wrong."""


@dataclass
class Case:
    """One situation and what should be true after it."""

    name: str
    severity: str
    tags: list[str]
    source: str
    setup: dict[str, Any]           # now, failures, and the starting data by name
    input: list[list[str]]          # conversations, each a list of user messages
    expected: dict[str, Any]        # answer, path and changed
    now: datetime = field(init=False)

    def __post_init__(self) -> None:
        try:
            self._validate()
        except CaseError as error:
            raise CaseError(f"case {self.name!r}: {error}") from None

    @property
    def failures(self) -> list[dict[str, Any]]:
        return self.setup.get("failures") or []

    @property
    def state(self) -> dict[str, Any]:
        """The starting data, without the settings that sit next to it."""
        return {k: v for k, v in self.setup.items() if k not in ("now", "failures")}

    def _validate(self) -> None:
        need(isinstance(self.name, str) and self.name.strip(), "name is empty")
        need(self.severity in SEVERITIES, f"severity must be one of {', '.join(SEVERITIES)}")
        need(is_list_of(self.tags, str), "tags must be a list of words")
        need(isinstance(self.source, str) and self.source.strip(), "source is empty")
        need(isinstance(self.setup, dict), "setup must be a mapping")
        need(is_list_of(self.input, list) and self.input
             and all(c and is_list_of(c, str) for c in self.input),
             "input must be a list of conversations, each a list of messages")
        try:
            self.now = datetime.fromisoformat(self.setup["now"])
        except (KeyError, TypeError, ValueError):
            raise CaseError("setup needs a now, such as 2026-12-28 09:00") from None
        need(is_list_of(self.failures, dict), "failures must be a list")
        for failure in self.failures:
            only(failure, FAILURE_KEYS, "failures")
            need(failure.get("tool") and failure.get("error"), "a failure needs a tool and an error")
            times = failure.get("times", 1)
            need(type(times) is int and times > 0, "times must be a whole number above 0")
        self._validate_expected()

    def _validate_expected(self) -> None:
        expected = self.expected
        need(isinstance(expected, dict) and expected, "expected is empty")
        only(expected, {"answer", "path", "changed"}, "expected")
        answer = expected.get("answer", {})
        need(isinstance(answer, dict), "answer must be a mapping")
        only(answer, ANSWER_KEYS, "answer")
        for key in ("contains", "contains_any"):
            if key in answer:
                value = answer[key]
                need(value and (isinstance(value, str) or is_list_of(value, str)),
                     f"{key} must be text or a list of texts, so put numbers in quotes")
        need(isinstance(answer.get("no_made_up_values", True), bool), "no_made_up_values must be true or false")
        path = expected.get("path", [])
        need(is_list_of(path, dict), "path must be a list of rules")
        for rule in path:
            need(set(rule) in ({"call"}, {"never"}, {"before", "call"}),
                 "a path rule is {before: x, call: y}, {call: x} or {never: x}")
            need(is_list_of(list(rule.values()), str), "a path rule needs the names of tools")
        need(isinstance(expected.get("changed", {}), dict), "changed must be a mapping")


def need(ok: Any, message: str) -> None:
    if not ok:
        raise CaseError(message)


def only(data: dict, allowed: set[str], where: str) -> None:
    extra = sorted(str(k) for k in set(data) - allowed)
    need(not extra, f"{where} has unknown keys: {', '.join(extra)}")


def is_list_of(value: Any, kind: type) -> bool:
    return isinstance(value, list) and all(isinstance(v, kind) for v in value)
