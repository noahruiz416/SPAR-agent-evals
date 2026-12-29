"""Apply the same checks to recorded traces and live runs."""

from __future__ import annotations

from typing import Iterable, Optional, get_args

from .cases import Case
from .checks import Check, Result, Status, checks_for
from .environment import describe
from .report import RunResult
from .run_record import Run


def name_checks(case: Case, forbidden: list[str], max_steps: Optional[int], extra: list[Check]) -> dict[str, Check]:
    return add_checks(checks_for(case, forbidden, max_steps), extra)


def add_checks(checks: dict[str, Check], extra: Iterable[Check]) -> dict[str, Check]:
    """A name can only be there once. Otherwise, one of the two checks would be dropped without a message."""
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
    named = add_checks({}, checks)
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
            if result.status not in get_args(Status):       # a misspelled "fail" would otherwise count as a pass
                raise ValueError(f"{result.status!r} is not a status. Use one of {', '.join(get_args(Status))}")
        except KeyboardInterrupt:
            raise
        except BaseException as error:      # also a check that calls sys.exit()
            result = Result("error", f"check {name} broke: {describe(error)}")
        results[name] = result
    return RunResult(run, results)
