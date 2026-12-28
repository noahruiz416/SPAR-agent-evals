"""Run cases against an agent, and score what happened."""

from __future__ import annotations

import copy
import threading
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Optional, Protocol, Union

from .cases import Case
from .checks import Check, Result, checks_for
from .environment import Environment, FakeTool, KitError, plain
from .report import CaseResult, Report, RunResult
from .run_record import ReplyStatus, Run
from .suite import Suite


@dataclass
class Reply:
    """What the agent said. `data` holds structured output, if it returns any."""

    text: str
    status: ReplyStatus = "done"
    data: Any = None


class Session(Protocol):
    """One conversation with the agent."""

    def send(self, message: str) -> Reply: ...

    def close(self) -> None: ...


@dataclass
class AgentSpec:
    """Everything the kit needs to know about an agent."""

    start: Callable[[Environment], Session]     # called once per conversation
    tools: list[FakeTool] = field(default_factory=list)
    forbidden: list[str] = field(default_factory=list)      # tools it must never call
    max_steps: Optional[int] = None             # tool and model calls in one run
    versions: dict[str, str] = field(default_factory=dict)  # saved with every run

    def __post_init__(self) -> None:
        if isinstance(self.forbidden, str):
            raise TypeError("forbidden must be a list of tool names")
        if not all(isinstance(t, FakeTool) for t in self.tools):
            raise TypeError("tools must be made with @fake_tool, so that a test never calls a real one")
        names = [t.name for t in self.tools]
        if len(set(names)) < len(names):
            raise ValueError("two tools have the same name")


def evaluate(agent: AgentSpec, suite: Union[Suite, Iterable[Case]], runs: int = 5, timeout: float = 300,
             checks: Iterable[Check] = (), major_pass_rate: float = 0.8) -> Report:
    """Run every case several times. `timeout` is in seconds per run, and `checks` are added to every case.

    `major_pass_rate` is the share of runs that a major case has to pass. Critical ones have to pass every run.
    """
    if not 0 < major_pass_rate <= 1:
        raise ValueError("major_pass_rate must be above 0 and at most 1")
    given = suite if isinstance(suite, Suite) else Suite(list(suite))
    suite, checks = given.cases, list(checks)
    if not suite or runs < 1:
        raise ValueError("there is nothing to run")     # otherwise it would look like a pass
    names = [c.name for c in suite]
    if len(set(names)) < len(names):
        raise ValueError("two cases have the same name")
    results = []
    for case in suite:
        case_checks = checks_for(case, agent.forbidden, agent.max_steps)
        for check in checks:
            name = getattr(check, "__name__", type(check).__name__)
            if name in case_checks:
                raise ValueError(f"two checks are called {name}")
            case_checks[name] = check
        records = [run_case(agent, case, attempt, timeout) for attempt in range(1, runs + 1)]
        results.append(CaseResult(case, [RunResult(r, score(case, r, case_checks)) for r in records]))
    return Report(results, major_pass_rate, dict(given.skipped), dict(given.unfilled))


def score(case: Case, run: Run, checks: dict[str, Check]) -> dict[str, Result]:
    """The result of each check on one run. If the kit broke, there is nothing to say about the agent."""
    if run.kit_error:
        return {"kit": Result("error", run.kit_error)}
    results = {}
    for name, check in checks.items():
        try:
            result = check(case, run)
            if not isinstance(result, Result):
                raise TypeError("a check must return a Result")
        except Exception as error:
            result = Result("error", f"check {name} broke: {type(error).__name__}: {error}")
        results[name] = result
    return results


def run_case(agent: AgentSpec, case: Case, attempt: int = 1, timeout: float = 300) -> Run:
    """One attempt at one case, in a fresh environment."""
    run = Run(f"{case.name}-{attempt}", "test", [], case.name, attempt, versions=dict(agent.versions))
    try:
        env = Environment(case, agent.tools, agent.forbidden)
    except Exception as error:
        run.kit_error = str(error)
        return run
    # python cannot stop a thread, so one that runs out of time is cut off from the environment instead
    worker = threading.Thread(target=converse, args=(agent, case, env), daemon=True)
    worker.start()
    worker.join(timeout)
    late = worker.is_alive()
    env._close()
    run.conversations = copy.deepcopy(env._conversations)
    run.before, run.after = env._before, copy.deepcopy(env._state)
    run.kit_error = env._kit_error
    if late and not run.kit_error:
        turns = run.conversations[-1].turns if run.conversations else []
        if turns and turns[-1].output is None:
            turns[-1].error = f"the agent took longer than {timeout:g} seconds"
        else:
            run.kit_error = f"starting or closing the agent took longer than {timeout:g} seconds"
    return run


def converse(agent: AgentSpec, case: Case, env: Environment) -> None:
    """Hold every conversation in the case. Memory carries over because it is part of the environment."""
    try:
        for messages in case.input:
            env._start_conversation()
            session = agent.start(env)
            going = all(send(session, message, env) for message in messages)
            try:
                session.close()
            except BaseException:
                if going:       # after a failed turn, that turn is the problem to report
                    raise
            if not going:
                return
    except BaseException as error:      # a crash outside of a reply is in the connection, not in the agent
        env._break(f"could not start or close the agent: {type(error).__name__}: {error}")


def send(session: Session, message: str, env: Environment) -> bool:
    """One turn. Returns False if the run cannot go on."""
    env._start_turn(message)
    try:
        reply = session.send(message)
    except KitError as error:
        env._break(str(error))
        return False
    except BaseException as error:
        env._end_turn(error=f"the agent crashed: {type(error).__name__}: {error}")
        return False
    if not isinstance(reply, Reply) or not isinstance(reply.text, str):
        env._break("send() must return a Reply with text")
        return False
    if reply.status not in ("done", "waiting_for_approval"):
        env._break(f"{reply.status!r} is not a reply status")
        return False
    try:
        data = plain(reply.data)
    except (TypeError, ValueError):
        env._break("the data in a Reply must be plain JSON types")
        return False
    env._end_turn(output=reply.text, status=reply.status, data=data)
    return env._kit_error is None
