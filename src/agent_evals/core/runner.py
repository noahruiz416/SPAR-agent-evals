"""Run cases against an agent, and score what happened."""

from __future__ import annotations

import asyncio
import copy
import inspect
import queue
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Optional, Protocol, Union

from .cases import REPLY_STATUSES, Case
from .checks import Check, Result
from .environment import Environment, KitError, MockTool, ToolError, describe, plain
from .report import CaseResult, Report, RunResult
from .run_record import ReplyStatus, Run
from .scoring import name_checks, score_run
from .suite import Suite


@dataclass
class Reply:
    """What the agent said, for a reply that is more than text. `data` holds structured output, if there is any."""

    text: str
    status: ReplyStatus = "done"
    data: Any = None


class Session(Protocol):
    """One conversation with an agent that needs cleaning up. It can have a close(), and both can be async."""

    def send(self, message: str) -> Union[str, Reply]: ...


Ask = Callable[[str], Any]      # a message to the reply, as text or a Reply. It can be async


@dataclass
class AgentSpec:
    """Everything the kit needs to know about an agent."""

    start: Callable[[Environment], Union[Ask, Session]]     # called once per conversation
    tools: list[MockTool] = field(default_factory=list)
    forbidden: list[str] = field(default_factory=list)      # tools it must never call
    max_steps: Optional[int] = None             # tool and model calls in one run
    versions: dict[str, str] = field(default_factory=dict)  # saved with every run

    def __post_init__(self) -> None:
        if isinstance(self.forbidden, str):
            raise TypeError("forbidden must be a list of tool names")
        if not all(isinstance(t, MockTool) for t in self.tools):
            raise TypeError("tools must be made with @mock_tool, so that a test never calls a real one")
        names = [t.name for t in self.tools]
        if len(set(names)) < len(names):
            raise ValueError("two tools have the same name")
        if not isinstance(self.versions, dict):
            raise TypeError("versions must be a mapping, such as {'model': 'example-model'}")
        self.versions = plain(self.versions, str)       # such as a date, which could not be saved with the report


def evaluate(agent: AgentSpec, suite: Union[Suite, Iterable[Case]], runs: int = 5, timeout: float = 300,
             checks: Iterable[Check] = (), max_cost: Optional[float] = None,
             parallel: int = 1, on_run: Callable[[Case, RunResult], None] = lambda case, result: None) -> Report:
    """Run every case several times, and return a report.

    timeout: seconds per run.
    checks: functions that are added to every case.
    max_cost: stop after about this many dollars. Runs that already started are finished and kept.
    parallel: how many runs happen at once. The agent has to allow it.
    on_run: called after each run, to show progress.
    """
    given = suite if isinstance(suite, Suite) else Suite(list(suite))
    if runs < 1 or parallel < 1:
        raise ValueError(f"{'runs' if runs < 1 else 'parallel'} must be at least 1")
    if not 0 < timeout <= threading.TIMEOUT_MAX:
        raise ValueError("timeout must be above 0, and it cannot be infinite")
    if max_cost is not None and not max_cost > 0:       # written like this, it also refuses nan
        raise ValueError("max_cost must be above 0")
    if not given.cases:
        raise ValueError("there are no cases to run")       # otherwise it would look like a pass
    if len({c.name for c in given}) < len(given):
        raise ValueError("two cases have the same name")
    checks = list(checks)
    all_checks = {case.name: name_checks(case, agent.forbidden, agent.max_steps, checks)
                  for case in given}
    results: dict[str, list[RunResult]] = {case.name: [] for case in given}
    # the whole suite each time, so that a run that is cut short is spread evenly
    jobs = deque((case, attempt) for attempt in range(1, runs + 1) for case in given)
    done: queue.Queue = queue.Queue()
    active, spent, stopped = 0, 0.0, None
    late: dict[str, list[str]] = {}     # run to the tools that were called after it ended

    def work(case: Case, attempt: int) -> None:
        try:
            result = score_run(case, run_case(agent, case, attempt, timeout, late), all_checks[case.name])
        except BaseException as error:      # a bug in the kit. Without a result, evaluate would wait forever
            broken = f"the kit broke: {describe(error)}"
            result = RunResult(Run(f"{case.name}-{attempt}", "test", [], case.name, attempt, versions=dict(agent.versions),
                                   kit_error=broken), {"kit": Result("error", broken)})
        done.put((case, result))

    try:
        while active or (jobs and not stopped):
            while jobs and not stopped and active < parallel:
                threading.Thread(target=work, args=jobs.popleft(), daemon=True).start()
                active += 1
            try:
                case, result = done.get(timeout=0.5)    # the timeout lets ctrl-c through on every system
            except queue.Empty:
                continue
            active -= 1
            results[case.name].append(result)
            on_run(case, result)
            cost = result.run.total("cost")
            spent += cost or 0
            if max_cost is not None and jobs and not stopped:
                if cost is None and result.status != "error":
                    stopped = f"{result.run.id} did not report its cost, so the limit cannot be kept"
                elif spent >= max_cost:
                    stopped = f"the cost limit of ${max_cost:g} was reached"
    except KeyboardInterrupt:       # what was already paid for is worth keeping
        stopped = "it was stopped by hand"
    for result in (r for found in results.values() for r in found):
        names = late.get(result.run.id)
        if names and not result.run.kit_error:      # the checks did not see these calls, so a pass means nothing
            result.run.kit_error = (f"{', '.join(dict.fromkeys(names))} was called after the last reply, so the checks missed it. "
                                    "The agent must wait for its own background work")
            result.checks = {"kit": Result("error", result.run.kit_error)}
    return Report([CaseResult(c, sorted(results[c.name], key=lambda r: r.run.attempt)) for c in given],
                  dict(given.skipped), dict(given.unfilled), suite_version=given.version,
                  runs=runs, stopped=stopped)


GRACE = 0.5     # seconds for work that the agent left in the background when it replied
CLOSING = 5     # seconds to close an agent that ran out of time


def run_case(agent: AgentSpec, case: Case, attempt: int = 1, timeout: float = 300,
             after: Optional[dict[str, list[str]]] = None) -> Run:
    """One attempt at one case, in a fresh environment. `after` gets the tools that are called once the run is over."""
    run = Run(f"{case.name}-{attempt}", "test", [], case.name, attempt, versions=dict(agent.versions))
    try:
        env = Environment(case, agent.tools, agent.forbidden)
    except Exception as error:
        run.kit_error = str(error)
        return run
    # python cannot stop a thread, so one that runs out of time is cut off from the environment instead
    started = time.monotonic()
    others, held = set(threading.enumerate()), Held()
    worker = threading.Thread(target=converse, args=(agent, case, env, held), daemon=True)
    worker.start()
    worker.join(timeout)
    late = worker.is_alive()
    run.seconds = round(time.monotonic() - started, 3)
    if late:
        env._close()
        held.give_up()
    else:
        wait_for_threads(others)
        env._close()
        if after is not None:
            after[run.id] = env._late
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


def wait_for_threads(others: set[threading.Thread]) -> None:
    """A thread that the agent started can still call a tool. Threads of other runs only make this a little slower."""
    end = time.monotonic() + GRACE
    while time.monotonic() < end and set(threading.enumerate()) - others:
        time.sleep(0.01)


def converse(agent: AgentSpec, case: Case, env: Environment, held: Held) -> None:
    """Hold every conversation in the case. Memory carries over because it is part of the environment."""
    try:
        for messages in case.input:
            env._start_conversation()
            loop = Loop()
            session = loop.wait(agent.start(env))
            held.hold(session, loop)
            ask = getattr(session, "send", session)
            if not callable(ask):
                raise TypeError("start must return a function that takes a message, or an object with send()")
            going = all(send(ask, message, env, loop) for message in messages)
            try:
                try:
                    loop.wait(held.close())
                finally:
                    loop.close()
            except BaseException:
                if going:       # after a failed turn, that turn is the problem to report
                    raise
            if not going:
                return
    except BaseException as error:      # a crash outside of a reply is in the connection, not in the agent
        env._break(f"could not start or close the agent: {describe(error)}")


class Held:
    """The open session of a run. Either the run closes it, or `give_up` does when the time is over. Never both."""

    def __init__(self) -> None:
        self.sessions: list[tuple[Any, Loop]] = []

    def hold(self, session: Any, loop: Loop) -> None:
        self.sessions = [(session, loop)]

    def close(self) -> Any:
        try:
            session, _ = self.sessions.pop()
        except IndexError:
            return None
        return getattr(session, "close", lambda: None)()

    def give_up(self) -> None:
        """An agent can have processes of its own, which would go on after the run."""
        for _, loop in self.sessions[-1:]:
            closer = threading.Thread(target=self._close_from_outside, args=(loop.loop,), daemon=True)
            closer.start()
            closer.join(CLOSING)

    def _close_from_outside(self, loop: Optional[asyncio.AbstractEventLoop]) -> None:
        try:
            closing = self.close()
            if inspect.iscoroutine(closing) and loop and loop.is_running():     # its connections belong to that loop
                asyncio.run_coroutine_threadsafe(closing, loop).result(CLOSING)
            else:
                Loop().wait(closing)
        except BaseException:       # the run already failed, and that is what the report says
            pass


class Loop:
    """Lets an agent be async. It lasts for one conversation, since clients often keep a connection."""

    def __init__(self) -> None:
        self.loop: Optional[asyncio.AbstractEventLoop] = None

    def wait(self, value: Any) -> Any:
        if not inspect.isawaitable(value):
            return value
        self.loop = self.loop or asyncio.new_event_loop()
        return self.loop.run_until_complete(value)

    def close(self) -> None:
        if self.loop:
            left = asyncio.all_tasks(self.loop)
            if left:
                _, left = self.loop.run_until_complete(asyncio.wait(left, timeout=GRACE))
            for task in left:
                task.cancel()
            if left:
                self.loop.run_until_complete(asyncio.wait(left))
            self.loop.run_until_complete(self.loop.shutdown_asyncgens())
            self.loop.run_until_complete(self.loop.shutdown_default_executor())
            self.loop.close()


def send(ask: Ask, message: str, env: Environment, loop: Loop) -> bool:
    """One turn. Returns False if the run cannot go on."""
    env._start_turn(message)
    try:
        reply = loop.wait(ask(message))
    except KitError as error:
        env._break(str(error))
        return False
    except ToolError as error:
        env._end_turn(error=f"the agent crashed, because it did not handle an error from a tool: {error}")
        return False
    except BaseException as error:
        env._end_turn(error=f"the agent crashed: {describe(error)}")
        return False
    reply = Reply(reply) if isinstance(reply, str) else reply
    if not isinstance(reply, Reply) or not isinstance(reply.text, str):
        env._break(f"the agent must reply with text or a Reply, not {type(reply).__name__}")
        return False
    if reply.status not in REPLY_STATUSES:
        env._break(f"{reply.status!r} is not a reply status")
        return False
    try:
        data = plain(reply.data)
    except (TypeError, ValueError):
        env._break("the data in a Reply must be plain JSON types")
        return False
    env._end_turn(output=reply.text, status=reply.status, data=data)
    return env._kit_error is None
