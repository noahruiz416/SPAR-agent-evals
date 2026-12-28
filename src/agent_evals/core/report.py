"""Results as text a person can read. Release rules and pass rates come with the severity report."""

from __future__ import annotations

from dataclasses import dataclass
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

    def __str__(self) -> str:
        passed = sum(r.status == "pass" for r in self.runs)
        lines = [f"{self.case.name}   {self.status.upper()}   {passed}/{len(self.runs)} runs passed",
                 self.case.severity]
        same: dict[str, list[int]] = {}         # runs that went wrong in the same way are listed once
        for r in self.runs:
            problem = r.first_problem()
            if problem:
                name, result = problem
                text = f"{'Kit error' if r.status == 'error' else name}: {result.reason}"
                if result.step:
                    text += f"\nFirst failure: {place(r.run, result.step)}"
                same.setdefault(text, []).append(r.run.attempt)
        for text, attempts in same.items():
            lines += ["", f"Run{'s' * (len(attempts) > 1)} {', '.join(map(str, attempts))}: {text}"]
        return "\n".join(lines)


@dataclass
class Report:
    cases: list[CaseResult]

    @property
    def passed(self) -> bool:
        """Every run of every case passed."""
        return all(c.status == "pass" for c in self.cases)

    def __str__(self) -> str:
        return "\n\n\n".join(str(c) for c in self.cases)


def place(run: Run, step_id: str) -> str:
    for number, conversation in enumerate(run.conversations, 1):
        for turn in conversation.turns:
            for step in turn.steps:
                if step.id == step_id:
                    return f"conversation {number}, {step.name} ({step.agent})"
    return step_id
