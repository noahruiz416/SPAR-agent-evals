"""What happened in every run, saved as JSON or as text that a person can read.

A case passes if all of its runs did. The report always shows how many, so 4 of 5 does not look like 0 of 5.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import uuid
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Optional, Union

from .cases import SEVERITIES, Case
from .changes import show
from .checks import Result, Status
from .run_record import Run, Step

SCHEMA_VERSION = "0.1"


@dataclass
class RunResult:
    run: Run
    checks: dict[str, Result]

    @property
    def status(self) -> Status:
        found = {r.status for r in self.checks.values()}
        return next((s for s in ("error", "fail", "pass") if s in found), "n/a")

    def first_problem(self) -> Optional[tuple[str, Result]]:
        """The failed check whose step came first. One without a step comes last."""
        if self.status not in ("fail", "error"):
            return None
        order = {s.id: i for i, s in enumerate(self.run.steps())}
        bad = [(n, r) for n, r in self.checks.items() if r.status == self.status]
        return min(bad, key=lambda pair: order.get(pair[1].step or "", len(order)))


@dataclass
class CaseResult:
    case: Case
    runs: list[RunResult]

    @property
    def status(self) -> Status:
        """A failure is a failure even if the kit broke in another run."""
        found = {r.status for r in self.runs}
        return next((s for s in ("fail", "error", "n/a") if s in found), "pass" if found else "n/a")

    @property
    def passed(self) -> int:
        return sum(r.status == "pass" for r in self.runs)

    def problems(self) -> str:
        """What went wrong. Runs that went wrong in the same way are listed once, with the reply of the first."""
        same: dict[str, list[int]] = {}
        replies: dict[str, str] = {}
        for r in self.runs:
            problem = r.first_problem()
            if problem:
                name, result = problem
                text = f"{'Kit error' if r.status == 'error' else name}: {result.reason}"
                if result.step:
                    text += f"\nFirst failure: {place(r.run, result.step)}"
                same.setdefault(text, []).append(r.run.attempt)
                reply = last_reply(r.run)
                if name not in ("answer", "turns") and reply:       # these checks already quote one
                    replies.setdefault(text, f"\nThe agent said: {reply!r}")
        return "\n\n".join(f"Run{'s' * (len(attempts) > 1)} {', '.join(map(str, attempts))}: {text}{replies.get(text, '')}"
                           for text, attempts in same.items())


@dataclass
class Report:
    cases: list[CaseResult]
    skipped: dict[str, str] = field(default_factory=dict)       # name to reason
    unfilled: dict[str, str] = field(default_factory=dict)      # name to what is missing
    suite_version: Optional[str] = None
    runs: Optional[int] = None              # how many runs each case should have
    stopped: Optional[str] = None           # why the run was cut short, if it was
    selected: list[str] = field(default_factory=list)   # the tags or cases that were picked, if not everything ran
    date: str = field(default_factory=lambda: date.today().isoformat())

    @property
    def passed(self) -> bool:
        """Every run of every case passed, and nothing was cut short."""
        return not self.stopped and not self.not_passed()

    def not_passed(self) -> list[CaseResult]:
        """The cases to look at, the most severe first."""
        return sorted((c for c in self.cases if c.status != "pass"), key=lambda c: SEVERITIES.index(c.case.severity))

    def kit_broke(self) -> bool:
        return any(r.status == "error" for c in self.cases for r in c.runs)

    def save(self, path: Union[str, Path]) -> None:
        """Save everything, including what the agent said and did. Keep it private if the data is.

        If this fails, an earlier report at the path is still there.
        """
        path, text = Path(path), self.to_json()
        if path.exists() and not path.is_file():        # a pipe, such as /dev/stdout. It cannot be swapped, and can be opened once
            path.write_text(text, encoding="utf-8")
            return
        path = Path(os.path.realpath(path))     # the file that a link points to, so that the link stays
        path.parent.mkdir(parents=True, exist_ok=True)
        replace_text(path, text)

    @classmethod
    def load(cls, path: Union[str, Path]) -> "Report":
        text = Path(path).read_text(encoding="utf-8")
        try:
            return cls.from_json(text)
        except (KeyError, TypeError, ValueError) as error:
            reason = "it is not JSON" if isinstance(error, json.JSONDecodeError) else str(error)
            raise ValueError(f"{path} cannot be read as a saved report: {reason}") from None

    def to_json(self) -> str:
        data: dict[str, Any] = {"schema_version": SCHEMA_VERSION,
                                **{k: v for k, v in vars(self).items() if k != "cases"}}
        data["cases"] = [{"case": c.case.to_dict(),
                          "runs": [{"run": asdict(r.run), "checks": {n: asdict(x) for n, x in r.checks.items()}}
                                   for r in c.runs]} for c in self.cases]
        return json.dumps(data, indent=1, default=str)      # a check of the user can put anything in a reason

    @classmethod
    def from_json(cls, text: str) -> "Report":
        data = json.loads(text)
        found = data.pop("schema_version", None) if isinstance(data, dict) else None
        if found != SCHEMA_VERSION:
            raise ValueError("it has no schema version" if found is None else
                             f"schema version {found} is not supported, expected {SCHEMA_VERSION}")
        data.pop("major_pass_rate", None)       # from before 0.4.0
        data["selected"] = data.pop("only", None) or data.get("selected", [])       # its name before 0.5.0
        data["cases"] = [
            CaseResult(Case(**c["case"]), [RunResult(Run.from_dict(r["run"]),
                                                     {n: Result(**x) for n, x in r["checks"].items()})
                                           for r in c["runs"]]) for c in data["cases"]]
        return cls(**data)

    def __str__(self) -> str:
        sections = [self.summary()]
        sections += [f"{line(c)}\n\n{c.problems()}".rstrip() for c in self.not_passed()]
        passed = [c for c in self.cases if c.status == "pass"]
        if passed:
            width = max(len(c.case.name) for c in passed)
            sections.append("\n".join(line(c, width) for c in passed))
        for title, names in (("Baseline scenarios that are not set up", self.unfilled), ("Skipped", self.skipped)):
            if names:
                sections.append(f"{title}:\n" + "\n".join(f"  {n}: {why}" for n, why in names.items()))
        return "\n\n\n".join(sections)

    def summary(self) -> str:
        passed = sum(c.status == "pass" for c in self.cases)
        lines = [f"{passed} of {len(self.cases)} cases passed"
                 + (f". Only {', '.join(self.selected)} was run" if self.selected else "")]
        if self.stopped:
            lines.append(f"Incomplete: {self.stopped}")
        costs = [r.run.total("cost") for c in self.cases for r in c.runs]
        known = [c for c in costs if c is not None]
        if known and len(known) == len(costs):
            lines.append(f"Cost: ${sum(known):.4f}")
        tags: dict[str, list[bool]] = {}
        for c in self.cases:
            for tag in c.case.tags:
                tags.setdefault(tag, []).append(c.status == "pass")
        return "\n".join(lines + [f"  {tag}: {sum(ok)}/{len(ok)}" for tag, ok in tags.items()])


def replace_text(path: Path, text: str) -> None:
    """Write a new file next to the old one and swap them, because a full disk would leave only a part of the text."""
    if path.exists():
        path.open("a").close()      # an error if the file is read-only, since a swap would ignore that
        if not os.access(path.parent, os.W_OK):     # there is no place for a new file
            path.write_text(text, encoding="utf-8")
            return
    new = path.with_name(f".{uuid.uuid4().hex}.tmp")
    try:
        new.write_text(text, encoding="utf-8")
        if path.exists():
            shutil.copymode(path, new)
        os.replace(new, path)
    finally:
        new.unlink(missing_ok=True)


def line(c: CaseResult, width: int = 0) -> str:
    status = f"{c.status.upper()}   {c.passed}/{len(c.runs)} runs passed" if c.runs else "NOT RUN"
    return f"{c.case.name:{width}}   {status}   {c.case.severity}"


CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")


def printable(text: str) -> str:
    """Text from a user or a model can have codes that change or hide what a terminal shows."""
    return CONTROL.sub(lambda m: f"\\x{ord(m[0]):02x}", text.replace("\r\n", "\n"))


def transcript(run: Run, limit: int = 500) -> str:
    """The whole run as text: what the user said, what the agent called and what it replied."""
    several = len({s.agent for s in run.steps()}) > 1
    lines: list[str] = []
    for number, conversation in enumerate(run.conversations, 1):
        if len(run.conversations) > 1:
            lines += [*([""] if lines else []), f"Conversation {number}"]
        for turn in conversation.turns:
            lines.append(f"User:   {indent(turn.input, limit)}")
            for step in turn.steps:
                lines.append(f"        {f'[{step.agent}] ' if several else ''}{describe_step(step, limit)}")
            if turn.output is not None:
                waiting = " (waiting for approval)" if turn.status == "waiting_for_approval" else ""
                lines.append(f"Agent:  {indent(turn.output, limit)}{waiting}")
            else:
                lines.append(f"Agent:  no reply{f', because {turn.error}' if turn.error else ' was logged'}")
    if run.kit_error:
        lines.append(f"Kit error: {run.kit_error}")
    return printable("\n".join(lines))


def describe_step(step: Step, limit: int) -> str:
    if step.type == "handoff":
        return f"handed off to {step.name}"
    if step.type == "model_call":
        tokens = [f"{n:,} tokens {way}" for n, way in ((step.tokens_in, "in"), (step.tokens_out, "out")) if n is not None]
        return f"model call to {step.name}" + (f": {', '.join(tokens)}" if tokens else "") + (f", failed: {step.error}" if step.error else "")
    given = step.input if isinstance(step.input, dict) else {} if step.input is None else {"input": step.input}
    result = f"failed: {step.error}" if step.error else shorten(show(step.output), limit)
    changed = f"   (changed {', '.join(step.extra['changed'])})" if step.extra.get("changed") else ""
    return f"{step.name}({shorten(', '.join(f'{k}={show(v)}' for k, v in given.items()), limit)}) -> {result}{changed}"


def indent(text: str, limit: int) -> str:
    return shorten(text, limit).replace("\n", "\n        ")


def shorten(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit] + "..."


def last_reply(run: Run, limit: int = 300) -> Optional[str]:
    turns = [t for c in run.conversations for t in c.turns]
    text = turns[-1].output if turns else None
    return shorten(text, limit) if text else None


def place(run: Run, step_id: str) -> str:
    for number, conversation in enumerate(run.conversations, 1):
        for turn in conversation.turns:
            for step in turn.steps:
                if step.id == step_id:
                    return f"conversation {number}, {step.name} ({step.agent})"
    return step_id
