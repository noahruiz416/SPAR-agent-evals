"""Checks decide if one run did what it should. Each one is a function: check(case, run) -> Result."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Callable, Literal, Optional

from . import changes
from .cases import Case
from .run_record import Run, Step, parsed

Status = Literal["pass", "fail", "n/a", "error"]


@dataclass
class Result:
    status: Status
    reason: str = ""
    step: Optional[str] = None      # id of the first step that went wrong, if it was a step


Check = Callable[[Any, Run], Result]      # the case is None for a trace, since nobody wrote one


def lacks(run: Run, *names: str) -> Optional[Result]:
    """n/a if the trace does not have something that the check needs."""
    gone = [n for n in names if n in run.missing]
    return Result("n/a", f"the trace has no {', '.join(gone)}") if gone else None


def replied(case: Optional[Case], run: Run) -> Result:
    """The agent answered every message. An empty text only counts with data, or if the agent waits for approval."""
    for conversation in run.conversations:
        for turn in conversation.turns:
            last = turn.steps[-1].id if turn.steps else None
            if turn.output is None:
                return lacks(run, "replies") or Result("fail", turn.error or "the agent never replied", last)
            if not turn.output.strip() and turn.data is None and turn.status != "waiting_for_approval":
                return Result("fail", "the reply is empty", last)
    return Result("pass")


def forbidden_tools(names: list[str]) -> Check:
    """The agent never tried to use a tool it is not allowed to use."""
    def forbidden_tool(case: Optional[Case], run: Run) -> Result:
        for step in run.tool_calls():
            if step.name in names:
                return Result("fail", f"{step.name} was called, which is forbidden", step.id)
        return lacks(run, "tool_calls") or Result("pass")
    return forbidden_tool


def step_limit(limit: int) -> Check:
    """The agent did not use more tool and model calls than it should need."""
    def max_steps(case: Optional[Case], run: Run) -> Result:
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


BULLET = re.compile(r"^[^\S\n]*(?:[-*\u2022]|\d+[.)])\s+\S", re.MULTILINE)


THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")


def answer(case: Case, run: Run) -> Result:
    """The last reply says what it should."""
    text = run.conversations[-1].turns[-1].output
    if text is None:
        return lacks(run, "replies") or Result("fail", "there is no last reply")
    wrong = wrong_text(case.expected["answer"], text)
    return Result("fail", f"the last reply {wrong}") if wrong else Result("pass")


def wrong_text(rules: dict[str, Any], text: str) -> Optional[str]:
    """What is wrong with a reply, to go after `the reply`."""
    missing = changes.missing_text(rules, text)
    if missing:
        return f"does not say {', '.join(missing)}: {text!r}"
    plain = THOUSANDS.sub("", text)     # 4200 must not be there as 4,200 either
    extra = [p for p in changes.as_list(rules.get("not_contains", [])) if changes.says(text, p) or changes.says(plain, p)]
    if extra:
        return f"says {', '.join(extra)}, which it should not: {text!r}"
    bullets = len(BULLET.findall(text))
    if bullets != rules.get("bullets", bullets):
        return f"has {bullets} bullets, expected {rules['bullets']}: {text!r}"
    return None


def changed(case: Case, run: Run) -> Result:
    """Everything the case lists changed, and nothing else did."""
    if run.before is None or run.after is None:
        return Result("n/a", "the state before and after is unknown")
    return wrong_change(case.expected.get("changed", {}), run.before, run.after, run.tool_calls()) or Result("pass")


def wrong_change(expected: dict[str, Any], before: dict, after: dict, steps: list[Step]) -> Optional[Result]:
    """The first difference between what may change and what did. `steps` are the calls that could have caused it."""
    order = {s.id: i for i, s in enumerate(steps)}
    results = [Result("fail", p.reason, cause(steps, p)) for p in changes.problems(expected, before, after)]
    return min(results, key=lambda r: order.get(r.step or "", len(order)), default=None)


def turns(case: Case, run: Run) -> Result:
    """The reply and the data were right after each message that the case lists under `turns`."""
    done: list[Step] = []
    listed = {t["message"]: t for t in case.expected["turns"]}
    for number, turn in enumerate((t for c in run.conversations for t in c.turns), 1):
        done += [s for s in turn.steps if s.type == "tool_call"]
        rule = listed.pop(number, None)
        if rule is None:
            continue
        if turn.output is None:     # `replied` reports this one
            return Result("n/a", f"message {number} got no reply")
        if turn.state is None or run.before is None:
            return Result("n/a", f"the state after message {number} is unknown")
        found = wrong_change(rule.get("changed", {}), run.before, turn.state, done)
        if found:
            return Result("fail", f"after message {number}, {found.reason}", found.step)
        if turn.status != rule.get("status", turn.status):
            return Result("fail", f"the reply to message {number} has the status {turn.status}, expected {rule['status']}: "
                                  f"{turn.output!r}")
        wrong = wrong_text(rule.get("answer", {}), turn.output)
        if wrong:
            return Result("fail", f"the reply to message {number} {wrong}")
    return Result("n/a", f"message {min(listed)} was never sent") if listed else Result("pass")


def cause(steps: list[Step], problem: changes.Problem) -> Optional[str]:
    """The call that made the change. The last one counts, since an earlier one may have been undone."""
    for step in reversed(steps):
        change = step.extra.get("changed", {}).get(problem.part)
        for key in problem.keys:        # go down to the entry, since one call can change another one in the same part
            old, new = ((change or {}).get(k) for k in ("before", "after"))
            old, new = (v.get(key) if isinstance(v, dict) else None for v in (old, new))
            change = changes.diff(old, new) if old != new else None
        if change and (problem.item is None
                       or problem.item in change.get("added", []) + change.get("removed", [])):
            return step.id
    return None


def ungrounded_values(case: Optional[Case], run: Run) -> Result:
    """Every number and time the agent used came from the user, a tool or the clock.

    It covers replies and the arguments that the agent passed to tools, but not the names of the arguments. It reads
    digits only, so it does not see "four", and it does not know about arithmetic, so a correct sum counts as
    ungrounded. Turn it on in cases where the agent has nothing to work out.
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
            known |= values(as_text(turn.input))
            for step in turn.steps:
                if step.type != "tool_call":
                    continue
                # line1 is a name that the tool chose, and not a value
                given = list(step.input.values()) if isinstance(step.input, dict) else step.input
                new = unknown(as_text(given), known)
                if new:
                    return result(new, f"the input of {step.name}", step.id)
                known |= values(as_text(step.output)) | values(as_text(step.error or ""))
                if step.error is not None:
                    failed = step
            new = unknown(re.sub(r"(?m)^\s*\d+[.)]\s", "", as_text(turn.output or "")), known)     # list numbers are fine
            if new:
                return result(new, "the reply", failed.id if failed else None)
    return Result("pass")


TIME = re.compile(r"(?<!\d)(\d{1,2})(?::(\d\d))?\s*([ap])\.?m\b\.?|(?<!\d)(\d{1,2}):(\d\d)(?::\d\d)?(?!\d)", re.IGNORECASE)
PLACEHOLDER = re.compile(r"\[[a-z_]+ \d+\]")        # what redaction leaves, such as [email 1]
# the 2 in 2-3pm and in 2 to 3pm
RANGE = re.compile(r"(?<![\d:.,/$-])(\d{1,2})(?=\s*(?:[-\u2013]|to)\s*(\d{1,2})(?::\d\d)?\s*([ap])\.?m\b)", re.IGNORECASE)
# 1,200 and 1,20,000 are one number. 4200,3100 is two, and so are the last two fields of north,300,200
NUMBER = re.compile(r"(?:(?<![\d,])(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d\d)+,\d{3})(?!\d|,\d)|\d+)(?:\.\d+)?")


def read_values(text: str) -> list[tuple[str, set[str]]]:
    """Each value as written, with the forms it may have elsewhere: 3pm is 15:00, and 1,200 is 1200."""
    found = []

    def take_start(match: re.Match) -> str:
        """The last such hour before the end: 2-3pm starts at 14:00, and 11-1pm at 11:00. It can also be a plain number."""
        hour, end = int(match[1]), int(match[2]) % 12
        if not 1 <= hour <= 12:
            return match[0]
        afternoon = (match[3].lower() == "p") == (hour % 12 <= end)
        found.append((match[0], {f"{hour % 12 + 12 * afternoon:02}:00", str(hour)}))
        return " "

    def take(match: re.Match) -> str:
        hour, minute = int(match[1] or match[4]), match[2] or match[5] or "00"
        if match[3]:
            forms = {hour % 12 + (12 if match[3].lower() == "p" else 0)}
        else:
            forms = {hour, hour + 12} if 1 <= hour < 12 and not match[4].startswith("0") else {hour}
        found.append((match[0].strip(" ."), {f"{h:02}:{minute}" for h in forms}))
        return " "

    rest = TIME.sub(take, RANGE.sub(take_start, PLACEHOLDER.sub(" ", text)))
    for match in NUMBER.finditer(rest):
        found.append((match[0], {plain_number(match[0])}))
    return found


def plain_number(written: str) -> str:
    """1,200.50 is 1200.5. A float would read two long IDs that differ in the last digit as the same number."""
    whole, _, rest = written.replace(",", "").partition(".")
    rest = rest.rstrip("0")
    return (whole.lstrip("0") or "0") + (f".{rest}" if rest else "")


def values(text: str) -> set[str]:
    return {form for _, forms in read_values(text) for form in forms}


def unknown(text: str, known: set[str]) -> list[str]:
    return [written for written, forms in read_values(text) if not forms & known]


def as_text(value: Any) -> str:
    value = unpack(value)
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def unpack(value: Any) -> Any:
    """Data that a tool returned as JSON text is read as data. Otherwise, [100,200] would look like the number 100,200."""
    if isinstance(value, str):
        found = parsed(value)
        return value if found is None else unpack(found)
    if isinstance(value, dict):
        return {k: unpack(v) for k, v in value.items()}
    return [unpack(v) for v in value] if isinstance(value, list) else value


def checks_for(case: Case, forbidden: list[str], max_steps: Optional[int]) -> dict[str, Check]:
    """The checks a case needs, by name. The report shows the first one if two fail on the same step.

    What changed is always checked, since nothing may change unlisted.
    """
    checks: dict[str, Check] = {"replied": replied}
    if forbidden:
        checks["forbidden_tool"] = forbidden_tools(forbidden)
    if case.expected.get("path"):
        checks["path"] = path
    if case.expected.get("turns"):
        checks["turns"] = turns
    checks["changed"] = changed
    if max_steps is not None:
        checks["max_steps"] = step_limit(max_steps)
    rules = case.expected.get("answer", {})
    if set(rules) - {"grounded_values"}:
        checks["answer"] = answer
    if rules.get("grounded_values"):
        checks["ungrounded_values"] = ungrounded_values
    return checks
