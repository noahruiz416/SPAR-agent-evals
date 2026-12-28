"""Turn results into a decision, and into text that a person can read.

Critical cases have to pass every run, major ones a set share of them, and minor ones are only tracked.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .cases import Case
from .checks import Result, Status
from .run_record import Run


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
        return next((s for s in ("fail", "error", "n/a") if s in found), "pass")

    @property
    def passed(self) -> int:
        return sum(r.status == "pass" for r in self.runs)

    def good_enough(self, major_pass_rate: float) -> bool:
        """The release rule. If the kit broke, nothing is known about that run, so it never counts as good."""
        if any(r.status == "error" for r in self.runs):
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

    @property
    def passed(self) -> bool:
        """Every run of every case passed, which is stricter than the release rule."""
        return all(c.status == "pass" for c in self.cases)

    def blocking(self) -> list[CaseResult]:
        return [c for c in self.cases if not c.good_enough(self.major_pass_rate)]

    def can_release(self) -> bool:
        """A case that is not filled in blocks as well. Skip it with a reason if it does not apply."""
        return not self.blocking() and not self.unfilled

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
        lines = ["CAN RELEASE" if self.can_release() else "BLOCKED",
                 f"{clean} of {len(self.cases)} cases passed every run, {blocking} block the release"]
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
