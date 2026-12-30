"""Test a case without the agent. A script stands in for it, so this calls no model and always gives the same result."""

from __future__ import annotations

import inspect
from dataclasses import dataclass
from typing import Any, Iterable

from .cases import Case
from .checks import Check, Status, checks_for
from .environment import ToolError
from .report import RunResult
from .run_record import Run
from .runner import AgentSpec, Reply, run_case
from .scoring import name_checks, score_run

TIMEOUT = 30        # seconds. Mock tools only work on data, so a script that needs longer is stuck


@dataclass
class Played:
    """What came out of one example of a case."""

    number: int             # from 1, in the order of the case
    expected: str           # pass or fail
    result: Status
    reason: str = ""        # why it failed or broke

    def problem(self) -> str:
        """What is wrong with the case, or nothing if the example did what it says."""
        if self.result == self.expected:
            return ""
        if self.result == "error":
            return f"example {self.number} broke: {self.reason}"
        if self.result == "fail":
            return f"example {self.number} should pass, and it fails. {self.reason}"
        return f"example {self.number} should fail, and it passes. The case doesn't notice this mistake"


def play(case: Case, agent: AgentSpec, own: Iterable[Check] = ()) -> list[Played]:
    """Run each example of a case on the mock tools, and score it like a real run. `own` are the checks of the user."""
    own, played = list(own), []
    for number, example in enumerate(case.examples, 1):
        run = run_case(scripted(example, agent), case, timeout=TIMEOUT)
        # the script would go on, as an agent does, and the example would then fail for another reason than the one it shows
        wrong = next((s.error for s in run.tool_calls() if s.error and s.error.startswith(f"wrong arguments for {s.name}:")), None)
        if wrong:
            played.append(Played(number, example["result"], "error", wrong))
            continue
        result = judge(case, run, checks_for(case, agent.forbidden, agent.max_steps), agent, own)
        name, problem = result.first_problem() or ("", None)
        reason = "" if problem is None else problem.reason if result.status == "error" else f"{name}: {problem.reason}"
        played.append(Played(number, example["result"], result.status, reason))
    return played


def scripted(example: dict[str, Any], agent: AgentSpec) -> AgentSpec:
    """An agent that makes the calls of an example and gives its replies."""
    def start(env):
        async def ask(message: str) -> Reply:
            reply = next(replies)
            for call in reply.get("calls", []):
                try:
                    result = env.tools[call["tool"]](**call.get("input", {}))
                    if inspect.isawaitable(result):
                        await result
                except ToolError:
                    pass        # a real agent sees this error and goes on, and the example says what it did next
            return Reply(reply["text"], reply.get("status", "done"), reply.get("data"))
        return ask

    replies = iter(example["replies"])      # one for each message, so they go on in the next conversation
    return AgentSpec(start, agent.tools, agent.forbidden, agent.max_steps)


def is_vacuous(case: Case, agent: AgentSpec, own: Iterable[Check] = ()) -> bool:
    """Whether a no-op agent passes. Such a case is vacuous, which is easy to miss in a draft."""
    no_op = AgentSpec(lambda env: lambda message: "", agent.tools, agent.forbidden)
    checks = checks_for(case, agent.forbidden, None)
    del checks["replied"]       # an empty reply always fails this one, which says nothing about the case
    return judge(case, run_case(no_op, case), checks, agent, list(own)).status == "pass"


def judge(case: Case, run: Run, checks: dict[str, Check], agent: AgentSpec, own: list[Check]) -> RunResult:
    """The checks of the user only run if the others pass, because one of them can call a model and cost money."""
    named = name_checks(case, agent.forbidden, agent.max_steps, own)
    result = score_run(case, run, checks)
    if own and result.status not in ("fail", "error"):
        result = score_run(case, run, {**checks, **{n: c for n, c in named.items() if c in own}})
    return result
