"""Turn results into a decision, and into text that a person can read.

Critical cases have to pass every run, major ones a set share of them, and minor ones are only tracked.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Optional, Union

from .cases import Case
from .checks import Result, Status
from .run_record import Run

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
        order = {s.id: i for i, s in enumerate(self.run.steps())}
        bad = [(n, r) for n, r in self.checks.items() if r.status == self.status]
        if self.status not in ("fail", "error"):
            return None
        return min(bad, key=lambda pair: order.get(pair[1].step, len(order)))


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

    def good_enough(self, major_pass_rate: float) -> bool:
        """The release gate. If the kit broke, nothing is known about that run, so it never counts as good."""
        if not self.runs or any(r.status == "error" for r in self.runs):
            return False
        if self.case.severity == "minor":
            return True
        needed = major_pass_rate if self.case.severity == "major" else 1
        return self.passed >= needed * len(self.runs) - 1e-9     # 0.8 * 5 is not always exactly 4

    def problems(self) -> str:
        """What went wrong. Runs that went wrong in the same way are listed once."""
        same: dict[str, list[int]] = {}
        for r in self.runs:
            problem = r.first_problem()
            if problem:
                name, result = problem
                text = f"{'Kit error' if r.status == 'error' else name}: {result.reason}"
                if result.step:
                    text += f"\nFirst failure: {place(r.run, result.step)}"
                same.setdefault(text, []).append(r.run.attempt)
        return "\n\n".join(f"Run{'s' * (len(attempts) > 1)} {', '.join(map(str, attempts))}: {text}"
                           for text, attempts in same.items())


@dataclass
class Report:
    cases: list[CaseResult]
    major_pass_rate: float = 0.8
    skipped: dict[str, str] = field(default_factory=dict)       # name to reason
    unfilled: dict[str, str] = field(default_factory=dict)      # name to what is missing
    suite_version: Optional[str] = None
    runs: Optional[int] = None              # how many runs each case should have
    stopped: Optional[str] = None           # why the run was cut short, if it was
    only: list[str] = field(default_factory=list)       # the tags or cases that were picked, if not everything ran
    date: str = field(default_factory=lambda: date.today().isoformat())

    @property
    def passed(self) -> bool:
        """Every run of every case passed, which is stricter than the release gate."""
        return all(c.status == "pass" for c in self.cases)

    def blocking(self) -> list[CaseResult]:
        return [c for c in self.cases if not c.good_enough(self.major_pass_rate)]

    def can_release(self) -> bool:
        """A case that is not filled in blocks as well, and so does a run that was cut short."""
        return not self.blocking() and not self.unfilled and not self.stopped

    def kit_broke(self) -> bool:
        return any(r.status == "error" for c in self.cases for r in c.runs)

    def save(self, path: Union[str, Path]) -> None:
        """Save everything, including what the agent said and did. Keep it private if the data is."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.to_json(), encoding="utf-8")

    @classmethod
    def load(cls, path: Union[str, Path]) -> "Report":
        return cls.from_json(Path(path).read_text(encoding="utf-8"))

    def to_json(self) -> str:
        data: dict[str, Any] = {"schema_version": SCHEMA_VERSION,
                                **{k: v for k, v in vars(self).items() if k != "cases"}}
        data["cases"] = [{"case": c.case.to_dict(),
                          "runs": [{"run": asdict(r.run), "checks": {n: asdict(x) for n, x in r.checks.items()}}
                                   for r in c.runs]} for c in self.cases]
        return json.dumps(data, indent=1)

    @classmethod
    def from_json(cls, text: str) -> "Report":
        data = json.loads(text)
        found = data.pop("schema_version", None) if isinstance(data, dict) else None
        if found != SCHEMA_VERSION:
            raise ValueError(f"this is not a report, or its version {found} is not supported")
        data["cases"] = [
            CaseResult(Case(**c["case"]), [RunResult(Run.from_json(json.dumps(r["run"])),
                                                     {n: Result(**x) for n, x in r["checks"].items()})
                                           for r in c["runs"]]) for c in data["cases"]]
        return cls(**data)

    def __str__(self) -> str:
        blocking = self.blocking()
        clean = [c for c in self.cases if c.status == "pass"]
        sections = [self.summary(len(blocking), len(clean))]
        for c in sorted((c for c in self.cases if c.status != "pass"), key=lambda c: c not in blocking):
            sections.append(f"{self.line(c, c in blocking)}\n\n{c.problems()}".rstrip())
        if clean:
            sections.append("\n".join(self.line(c, False) for c in clean))
        for title, names in (("Not filled in, blocks release", self.unfilled), ("Skipped", self.skipped)):
            if names:
                sections.append(f"{title}:\n" + "\n".join(f"  {n}: {why}" for n, why in names.items()))
        return "\n\n\n".join(sections)

    def summary(self, blocking: int, clean: int) -> str:
        good = f"PASSED, but only {', '.join(self.only)} was run" if self.only else "CAN RELEASE"
        lines = [good if self.can_release() else "BLOCKED",
                 *([f"Cut short: {self.stopped}"] if self.stopped else []),
                 f"{clean} of {len(self.cases)} cases passed every run, {blocking} block the release"
                 + (f", and {len(self.unfilled)} more are not filled in" if self.unfilled else "")]
        tags: dict[str, list[bool]] = {}
        for c in self.cases:
            for tag in c.case.tags:
                tags.setdefault(tag, []).append(c.status == "pass")
        lines += [f"  {tag}: {sum(ok)}/{len(ok)}" for tag, ok in tags.items()]
        return "\n".join(lines)

    def line(self, c: CaseResult, blocks: bool) -> str:
        label, note = c.status.upper(), c.case.severity
        if blocks:
            note += ", blocks release"
        elif c.status != "pass":
            note += ", tracked only" if c.case.severity == "minor" else f", within the {self.major_pass_rate:.0%} it needs"
        return f"{c.case.name}   {label}   {c.passed}/{len(c.runs)} runs passed\n{note}" if label != "PASS" else \
            f"{c.case.name}   PASS   {c.passed}/{len(c.runs)} runs passed   {note}"


def place(run: Run, step_id: str) -> str:
    for number, conversation in enumerate(run.conversations, 1):
        for turn in conversation.turns:
            for step in turn.steps:
                if step.id == step_id:
                    return f"conversation {number}, {step.name} ({step.agent})"
    return step_id
