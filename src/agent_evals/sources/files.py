"""Read traces from files. This works with every tool that can export its logs, and needs no account."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator, Optional, Union

from ..core.report import SCHEMA_VERSION as REPORT_VERSION
from ..core.run_record import Conversation, Run, Step, Turn
from .redaction import redact as basic_redact

STEP_FIELDS = {"tool_inputs": "input", "tool_outputs": "output"}


class FileSource:
    """Traces in a .json or .jsonl file, or a folder of them. docs/traces.md has the formats.

    convert: turns one record of your own format into a turn, or into None to leave it out.
    redact: what is applied to every run. Pass a `redactor(...)` with more rules, or None for data that has nothing
        private in it.
    """

    def __init__(self, path: Union[str, Path], convert: Optional[Callable[[dict], Optional[dict]]] = None,
                 redact: Optional[Callable[[Run], Run]] = basic_redact):
        self.path, self.convert, self.redact = Path(path), convert, redact

    def fetch(self, since: Union[str, datetime, None] = None, filter: Optional[Callable[[Run], bool]] = None,
              limit: Optional[int] = None) -> list[Run]:
        """The runs in the files, oldest file first. A run whose time is unknown is kept, whatever `since` is."""
        found: list[Run] = []
        for run in self._runs():
            if limit is not None and len(found) >= limit:
                break
            started = start_of(run)
            if since is not None and started is not None and started < parse_time(since):
                continue
            run = self.redact(run) if self.redact else run
            if filter is None or filter(run):
                found.append(run)
        return found

    def _runs(self) -> Iterator[Run]:
        if not self.path.exists():
            raise ValueError(f"there is no {self.path}")
        files = [self.path]
        if self.path.is_dir():
            files = sorted(f for f in self.path.rglob("*") if f.suffix in (".json", ".jsonl"))
        turns: dict[str, list[dict]] = {}       # one session can be spread over several files
        for file in files:
            for where, record in read(file):
                try:
                    if self.convert:
                        record = self.convert(record)
                        if record is None:
                            continue
                    if "conversations" in record:
                        yield Run.from_json(json.dumps(record))
                    else:
                        turns.setdefault(str(record["session_id"]), []).append(record)
                except (KeyError, TypeError, ValueError, AttributeError) as error:
                    raise ValueError(f"{where}: not a run or a turn ({type(error).__name__}: {error})") from None
        for session, records in turns.items():
            try:
                yield join(session, records)
            except (KeyError, TypeError, ValueError, AttributeError) as error:
                raise ValueError(f"{self.path}, session {session}: {type(error).__name__}: {error}") from None


def read(file: Path) -> Iterator[tuple[str, dict]]:
    text = file.read_text(encoding="utf-8")
    if file.suffix == ".jsonl":
        for number, line in enumerate(text.splitlines(), 1):
            if line.strip():
                try:
                    yield f"{file}, line {number}", json.loads(line)
                except ValueError as error:
                    raise ValueError(f"{file}, line {number}: {error}") from None
        return
    try:
        data = json.loads(text)
    except ValueError as error:
        raise ValueError(f"{file}: {error}") from None
    if isinstance(data, dict) and "cases" in data and data.get("schema_version") == REPORT_VERSION:
        data = [r["run"] for c in data["cases"] for r in c["runs"]]     # a saved report holds runs as well
    for number, record in enumerate(data if isinstance(data, list) else [data], 1):
        yield f"{file}, record {number}", record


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
