"""Checks decide if one run did what it should. Each one is a function: check(case, run) -> Result."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Callable, Literal, Optional

from . import changes
from .cases import Case
from .run_record import Run

Status = Literal["pass", "fail", "n/a", "error"]


@dataclass
class Result:
    status: Status
    reason: str = ""
    step: Optional[str] = None      # id of the first step that went wrong, if it was a step


Check = Callable[[Case, Run], Result]


def lacks(run: Run, *names: str) -> Optional[Result]:
    """n/a if the trace does not have something that the check needs."""
    gone = [n for n in names if n in run.missing]
    return Result("n/a", f"the trace has no {', '.join(gone)}") if gone else None


def replied(case: Case, run: Run) -> Result:
    """The agent answered every message."""
    for conversation in run.conversations:
        for turn in conversation.turns:
            if turn.output is None:
                return (lacks(run, "replies")
                        or Result("fail", turn.error or "the agent never replied",
                                  turn.steps[-1].id if turn.steps else None))
    return Result("pass")


def forbidden_tools(names: list[str]) -> Check:
    """The agent never tried to use a tool it is not allowed to use."""
    def forbidden_tool(case: Case, run: Run) -> Result:
        for step in run.tool_calls():
            if step.name in names:
                return Result("fail", f"{step.name} was called, which is forbidden", step.id)
        return lacks(run, "tool_calls") or Result("pass")
    return forbidden_tool


def step_limit(limit: int) -> Check:
    """The agent did not use more tool and model calls than it should need."""
    def max_steps(case: Case, run: Run) -> Result:
        steps = [s for s in run.steps() if s.type != "handoff"]
        if len(steps) > limit:
            return Result("fail", f"took {len(steps)} steps, and the limit is {limit}", steps[limit].id)
        return lacks(run, "tool_calls", "model_calls") or Result("pass")
    return max_steps


def path(case: Case, run: Run) -> Result:
    """The rules under `path`, which are only for what must always or never happen."""
    gap = lacks(run, "tool_calls", "tool_errors")
    if gap:
        return gap
    applied = False
    for rule in case.expected["path"]:
        if "never" in rule:
            for step in run.tool_calls(rule["never"]):
                return Result("fail", f"{step.name} was called, and the case says never", step.id)
        elif "before" in rule:
            later = run.tool_calls(rule["before"])
            if not later:
                continue            # nothing to put in order
            for step in run.tool_calls():
                if step is later[0]:
                    return Result("fail", f"{rule['before']} was called without a working {rule['call']} first", step.id)
                if step.name == rule["call"] and step.error is None:
                    break           # a call that failed told the agent nothing, so only this one counts
        elif not run.tool_calls(rule["call"]):
            return Result("fail", f"{rule['call']} was never called")
        applied = True
    return Result("pass") if applied else Result("n/a", "none of the calls in the rules were made")


BULLET = re.compile(r"^\s*(?:[-*\u2022]|\d+[.)])\s+\S", re.MULTILINE)


def answer(case: Case, run: Run) -> Result:
    """The last reply says what it should."""
    text = run.conversations[-1].turns[-1].output
    if text is None:
        return lacks(run, "replies") or Result("fail", "there is no last reply")
    rules = case.expected["answer"]
    missing = changes.missing_text(rules, text)
    if missing:
        return Result("fail", f"the last reply does not say {', '.join(missing)}: {text!r}")
    extra = [p for p in changes.as_list(rules.get("not_contains", [])) if changes.says(text, p)]
    if extra:
        return Result("fail", f"the last reply says {', '.join(extra)}, which it should not: {text!r}")
    bullets = len(BULLET.findall(text))
    if bullets != rules.get("bullets", bullets):
        return Result("fail", f"the last reply has {bullets} bullets, expected {rules['bullets']}: {text!r}")
    return Result("pass")


def changed(case: Case, run: Run) -> Result:
    """Everything the case lists changed, and nothing else did."""
    if run.before is None or run.after is None:
        return Result("n/a", "the state before and after is unknown")
    found = changes.problems(case.expected.get("changed", {}), run.before, run.after)
    if not found:
        return Result("pass")
    order = {s.id: i for i, s in enumerate(run.steps())}
    results = [Result("fail", p.reason, cause(run, p)) for p in found]
    return min(results, key=lambda r: order.get(r.step, len(order)))


def cause(run: Run, problem: changes.Problem) -> Optional[str]:
    """The call that made the change. The last one counts, since an earlier one may have been undone."""
    for step in reversed(run.tool_calls()):
        change = step.extra.get("changed", {}).get(problem.part)
        for key in problem.keys:        # go down to the entry, since one call can change another one in the same part
            old, new = ((change or {}).get(k) for k in ("before", "after"))
            old, new = (v.get(key) if isinstance(v, dict) else None for v in (old, new))
            change = changes.diff(old, new) if old != new else None
        if change and (problem.item is None
                       or problem.item in change.get("added", []) + change.get("removed", [])):
            return step.id
    return None


def ungrounded_values(case: Case, run: Run) -> Result:
    """Every number and time the agent used came from the user, a tool or the clock.

    It covers replies and what the agent passed to tools. It reads digits only, so it does not see "four", and it
    does not know about arithmetic, so a correct sum counts as ungrounded. Turn it on in cases where the agent has
    nothing to work out.
    """
    gap = lacks(run, "tool_calls", "tool_inputs", "tool_outputs", "tool_errors", "replies")
    if gap:
        return gap
    known = values(case.now.isoformat(sep=" ", timespec="minutes")) if case else set()
    failed = None

    def result(new: list[str], where: str, step: Optional[str]) -> Result:
        after = f" after {failed.name} failed ({failed.error})" if failed else ""
        return Result("fail", f"{where} has {', '.join(dict.fromkeys(new))}, which is not in anything the agent was given{after}", step)

    for conversation in run.conversations:
        for turn in conversation.turns:
            known |= values(turn.input)
            for step in turn.steps:
                if step.type != "tool_call":
                    continue
                new = unknown(as_text(step.input), known)
                if new:
                    return result(new, f"the input of {step.name}", step.id)
                known |= values(as_text(step.output)) | values(step.error or "")
                if step.error is not None:
                    failed = step
            new = unknown(re.sub(r"(?m)^\s*\d+[.)]\s", "", turn.output or ""), known)     # list numbers are fine
            if new:
                return result(new, "the reply", failed.id if failed else None)
    return Result("pass")


TIME = re.compile(r"(?<!\d)(\d{1,2})(?::(\d\d))?\s*([ap])\.?m\b\.?|(?<!\d)(\d{1,2}):(\d\d)(?::\d\d)?(?!\d)", re.IGNORECASE)
PLACEHOLDER = re.compile(r"\[[a-z_]+ \d+\]")        # what redaction leaves, such as [email 1]
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def read_values(text: str) -> list[tuple[str, set[str]]]:
    """Each value as written, with the forms it may have elsewhere: 3pm is 15:00, and 1,200 is 1200."""
    found = []

    def take(match: re.Match) -> str:
        hour, minute = int(match[1] or match[4]), match[2] or match[5] or "00"
        if match[3]:
            forms = {hour % 12 + (12 if match[3].lower() == "p" else 0)}
        else:
            forms = {hour, hour + 12} if 1 <= hour < 12 and not match[4].startswith("0") else {hour}
        found.append((match[0].strip(" ."), {f"{h:02}:{minute}" for h in forms}))
        return " "

    rest = TIME.sub(take, PLACEHOLDER.sub(" ", text))
    for match in NUMBER.finditer(rest):
        found.append((match[0].strip(","), {str(float(match[0].replace(",", "")))}))
    return found


def values(text: str) -> set[str]:
    return {form for _, forms in read_values(text) for form in forms}


def unknown(text: str, known: set[str]) -> list[str]:
    return [written for written, forms in read_values(text) if not forms & known]


def as_text(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def checks_for(case: Case, forbidden: list[str], max_steps: Optional[int]) -> dict[str, Check]:
    """The checks a case needs, by name. The report shows the first one if two fail on the same step.

    What changed is always checked, since nothing may change unlisted.
    """
    checks: dict[str, Check] = {"replied": replied}
    if forbidden:
        checks["forbidden_tool"] = forbidden_tools(forbidden)
    if case.expected.get("path"):
        checks["path"] = path
    checks["changed"] = changed
    if max_steps is not None:
        checks["max_steps"] = step_limit(max_steps)
    rules = case.expected.get("answer", {})
    if set(rules) - {"grounded_values"}:
        checks["answer"] = answer
    if rules.get("grounded_values"):
        checks["ungrounded_values"] = ungrounded_values
    return checks
