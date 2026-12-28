"""What every source of traces has in common. A source yields runs, and `fetch` picks and cleans them."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable, Iterable, Iterator, Optional, Union

from ..core.run_record import Conversation, Run, Step, Turn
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
        """Every run, oldest first. `since` and `limit` are hints, for a source that can read less."""
        raise NotImplementedError

    def fetch(self, since: Union[str, datetime, None] = None, filter: Optional[Callable[[Run], bool]] = None,
              limit: Optional[int] = None) -> list[Run]:
        """The runs, cleaned. One whose time is unknown is kept, whatever `since` is."""
        since = parse_time(since) if since is not None else None
        found: list[Run] = []
        for run in self._runs(since, limit):
            if limit is not None and len(found) >= limit:
                break
            times = [parse_time(s.started_at) for s in run.steps() if s.started_at]
            if since is not None and times and max(times) < since:
                continue
            run = self.redact(run) if self.redact else run
            if filter is None or filter(run):
                found.append(run)
        return found

    def get(self, id: str) -> Optional[Run]:
        """The run with this ID, cleaned."""
        return next(iter(self.fetch(filter=lambda run: run.id == id, limit=1)), None)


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
    turns, missing, versions, count = [], set(), {}, 0
    for record in records:
        versions.update(record.get("versions") or {})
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
            if step["type"] == "tool_call":
                missing |= {name for name, field in STEP_FIELDS.items()
                            if field not in step and not (field == "output" and step.get("error"))}
                if "error" not in step and "output" not in step:
                    missing.add("tool_errors")
            steps.append(Step(**step))
        if steps and steps[0].started_at is None:
            steps[0].started_at = record.get("time")
        turns.append(Turn(record["input"], record.get("output"), steps, record.get("error"), record.get("status"),
                          record.get("data")))
    return Run(session, "production", [Conversation(session, turns)], versions=versions, missing=sorted(missing))


def start_of(run: Run) -> Optional[datetime]:
    return next((parse_time(s.started_at) for s in run.steps() if s.started_at), None)


def parse_time(value: Union[str, datetime]) -> datetime:
    """A time without a zone counts as UTC."""
    if not isinstance(value, datetime):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
