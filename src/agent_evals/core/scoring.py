"""Apply the same checks to recorded traces and live runs."""

from __future__ import annotations

from typing import Iterable, Optional

from .cases import Case
from .checks import Check, Result, checks_for
from .environment import describe
from .report import RunResult
from .run_record import Run


def name_checks(case: Case, forbidden: list[str], max_steps: Optional[int], extra: list[Check]) -> dict[str, Check]:
    checks = checks_for(case, forbidden, max_steps)
    for check in extra:
        name = check_name(check)
        if name in checks:
            raise ValueError(f"two checks are called {name}")
        checks[name] = check
    return checks


def check_name(check: Check) -> str:
    return getattr(check, "__name__", type(check).__name__)


def score(traces: Iterable[Run], checks: Iterable[Check], case: Optional[Case] = None) -> list[RunResult]:
    """Run checks on traces that already exist. Without a case, use checks that do not read one."""
    named = {check_name(c): c for c in checks}
    return [score_run(case, run, named) for run in traces]


def score_run(case: Optional[Case], run: Run, checks: dict[str, Check]) -> RunResult:
    """The result of each check on one run. If the kit broke, there is nothing to say about the agent."""
    if run.kit_error:
        return RunResult(run, {"kit": Result("error", run.kit_error)})
    results = {}
    for name, check in checks.items():
        try:
            result = check(case, run)
            if not isinstance(result, Result):
                raise TypeError("a check must return a Result")
        except Exception as error:
            result = Result("error", f"check {name} broke: {describe(error)}")
        results[name] = result
    return RunResult(run, results)
