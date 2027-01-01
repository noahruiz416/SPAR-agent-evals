"""What every source of traces has in common. A source yields runs, and `fetch` picks and cleans them."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any, Callable, Iterable, Iterator, Optional, Union, get_args

from ..core.run_record import Conversation, Run, Step, StepType, Turn
from .redaction import redact as basic_redact

STEP_FIELDS = {"tool_inputs": "input", "tool_outputs": "output"}


class Source:
    """A place that has traces. To add one, write `_runs`.

    redact: what is applied to every run. Pass a `redactor(...)` with more rules, or None for data that has nothing
        private in it.
    """

    def __init__(self, redact: Optional[Callable[[Run], Run]] = basic_redact):
        self.redact = redact

    def _runs(self, since: Optional[datetime], limit: Optional[int]) -> Iterator[Run]:
        """Every run. `since` and `limit` (the newest ones) are hints, for a source that can read less."""
        raise NotImplementedError

    def fetch(self, since: Union[str, datetime, None] = None, filter: Optional[Callable[[Run], bool]] = None,
              limit: Optional[int] = None) -> list[Run]:
        """The runs, cleaned, with the newest at the end. `limit` keeps the newest.

        A run whose time is unknown is kept, whatever `since` is. If there is one, the runs stay in the order of the source.
        """
        since = parse_time(since) if since is not None else None
        found: list[tuple[Optional[datetime], Run]] = []
        for run in self._runs(since, limit if filter is None else None):
            last = max(times_of(run), default=None)
            if since is not None and last is not None and last < since:
                continue
            run = self._clean(run)
            if filter is None or filter(run):
                found.append((last, run))
        dated = [(last, run) for last, run in found if last is not None]
        if len(dated) == len(found):
            dated.sort(key=lambda pair: pair[0])
            runs = [run for _, run in dated]
        else:
            runs = [run for _, run in found]
        return runs if limit is None else runs[max(0, len(runs) - limit):]

    def get(self, id: str) -> Optional[Run]:
        """The run with this ID, cleaned. It also takes the ID that `fetch` shows in place of a private one."""
        for run in self._runs(None, None):
            if id in (run.id, public_id(run.id)):
                return self._clean(run)
        return None

    def _clean(self, run: Run) -> Run:
        clean = self.redact(run) if self.redact else run
        for turn in (t for c in clean.conversations for t in c.turns):      # a log can have data here, and the checks read text
            turn.input = message_text(turn.input)
            turn.output = None if turn.output is None else message_text(turn.output)
        if clean.id != run.id:      # a placeholder is only unique in its own run
            clean.id = public_id(run.id)
        return clean


def message_text(value: Any) -> str:
    if value is None:
        return ""
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def public_id(id: str) -> str:
    """Tells conversations apart in a list. A phone number can be worked out from it, so it does not go in a draft."""
    return "id-" + hashlib.sha256(id.encode()).hexdigest()[:10]


def is_public_id(id: str) -> bool:
    return re.fullmatch("id-[0-9a-f]{10}", id) is not None


def join_all(records: Iterable[dict], where: str) -> Iterator[Run]:
    """Turns with the same session ID become one run."""
    turns: dict[str, list[dict]] = {}
    for record in records:
        turns.setdefault(str(record["session_id"]), []).append(record)
    for session, found in turns.items():
        try:
            yield join(session, found)
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            raise ValueError(f"{where}, session {session}: {type(error).__name__}: {error}") from None


def join(session: str, records: list[dict]) -> Run:
    """Turns that were logged one by one become one run. What the log does not have is listed in `missing`."""
    if all(r.get("time") for r in records):
        records = sorted(records, key=lambda r: parse_time(r["time"]))
    turns, count = [], 0
    missing: set[str] = set()
    versions: dict[str, str] = {}
    for record in records:
        versions.update(record.get("versions") or {})
        missing.update(record.get("missing") or [])
        if "output" not in record:
            missing.add("replies")
        if "steps" not in record:
            missing |= {"tool_calls", "model_calls"}
        steps, ids = [], {}
        for step in record.get("steps") or []:
            count += 1
            step = dict(step)
            ids[step.get("id", count)] = f"s{count}"        # ids only have to be unique in their own turn
            step["id"] = f"s{count}"
            if step.get("parent_id") is not None:
                step["parent_id"] = ids.get(step["parent_id"])      # a parent that was not logged is unknown
            step.setdefault("agent", "agent")
            step.setdefault("type", "tool_call")
            if step["type"] not in get_args(StepType):      # no check would look at it
                raise ValueError(f"{step['type']!r} is not a type of step. Use one of {', '.join(get_args(StepType))}")
            if step["type"] == "tool_call":
                missing |= {name for name, field in STEP_FIELDS.items()
                            if field not in step and not (field == "output" and step.get("error"))}
                if "error" not in step and "output" not in step:
                    missing.add("tool_errors")
            steps.append(Step(**step))
        turns.append(Turn(record["input"], record.get("output"), steps, record.get("error"), record.get("status"),
                          record.get("data"), record.get("time")))
    return Run(session, "production", [Conversation(session, turns)], versions=versions, missing=sorted(missing))


def start_of(run: Run) -> Optional[datetime]:
    return min(times_of(run), default=None)


def times_of(run: Run) -> list[datetime]:
    logged = [t.time for c in run.conversations for t in c.turns] + [s.started_at for s in run.steps()]
    return [parse_time(time) for time in logged if time]


def parse_time(value: Union[str, datetime]) -> datetime:
    """A time without a zone counts as UTC."""
    if not isinstance(value, datetime):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
