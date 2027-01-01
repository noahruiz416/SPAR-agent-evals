"""What an agent works with during a test: mock tools, initial state, injected failures and a fixed clock.

Everything the agent does goes through here, so it is also what writes the steps of the run record.
"""

from __future__ import annotations

import copy
import inspect
import json
import math
import threading
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Optional, Union

from .cases import Case, CaseError
from .changes import diff, problems, same
from .run_record import Conversation, Step, StepType, Turn


class ToolError(Exception):
    """A tool failed in a way the agent is meant to see and handle."""


class KitError(Exception):
    """The test itself is broken, so the result says nothing about the agent."""


class MockTool:
    """A test double with the interface of a real tool. It runs against the in-memory state of the case, and nothing else."""

    def __init__(self, function: Callable, name: str, changes: Iterable[str], like: Optional[Callable] = None):
        if isinstance(changes, str):
            raise TypeError("changes must be a list of names")
        self.function = function
        self.name = name
        self.changes = tuple(changes)
        self.is_async = inspect.iscoroutinefunction(like or function)       # the agent awaits it, as in the product
        self.description = (like and inspect.getdoc(like)) or inspect.getdoc(function) or ""
        signature = signature_of(function)
        parameters = list(signature.parameters.values())
        if not parameters:
            raise TypeError(f"mock tool {name} must take the state as its first argument")
        # the signature of the real tool, which is what the agent should see
        self.signature = signature.replace(parameters=parameters[1:])
        if like:
            self._copy_signature(like)

    def _copy_signature(self, real: Callable) -> None:
        """The agent then sees the same arguments as in the product, and a tool that changed is noticed here."""
        signature = signature_of(real)
        parameters = list(signature.parameters.values())
        if parameters and parameters[0].name == "self":     # a method that was taken from its class
            parameters = parameters[1:]
        mine, others = list(self.signature.parameters), [p.name for p in parameters]
        if mine != others:
            raise TypeError(f"mock tool {self.name} takes {', '.join(mine) or 'nothing'}, and the real one takes "
                            f"{', '.join(others) or 'nothing'}")
        self.signature = signature.replace(parameters=parameters)


def mock_tool(name: Union[str, Callable, None] = None, changes: Iterable[str] = (), like: Optional[Callable] = None) -> Any:
    """Turn a function into a mock tool.

    changes: the parts of the state it may change. A tool that changes nothing can use `@mock_tool` without brackets.
    like: the real tool. The mock takes over its name, arguments and description, and has to have the same arguments.
    """
    if callable(name):
        return MockTool(name, name.__name__, ())
    if like and not hasattr(like, "__name__"):
        raise TypeError(f"like needs the plain function instead of a {type(like).__name__}. For a tool made with LangChain's "
                        "@tool, that is my_tool.func")
    return lambda function: MockTool(function, name or (like or function).__name__, changes, like)


def signature_of(function: Callable) -> inspect.Signature:
    try:
        return inspect.signature(function, eval_str=True)
    except NameError:       # a type that is only imported for a type checker
        return inspect.signature(function)


class Tools(dict):
    """Tool functions by name. A tool that has no mock version never reaches the real one."""

    def __init__(self, functions: dict[str, Callable], missing: Callable[[str], Callable]):
        super().__init__(functions)
        self._missing = missing

    def __missing__(self, name: str) -> Callable:
        return self._missing(name)


class Environment:
    """What an agent gets in `start(env)`. Names that start with an underscore are for the runner."""

    def __init__(self, case: Case, tools: Iterable[MockTool] = (), forbidden: Iterable[str] = ()):
        self.now: datetime = case.now
        self._tools = {t.name: t for t in tools}
        self._forbidden = frozenset(forbidden)
        self._failures = copy.deepcopy(case.failures)
        self._replay = plain(case.replay)       # what the real tools returned, from a trace
        self._state = plain(case.state)
        for tool in self._tools.values():
            for part in tool.changes:
                self._state.setdefault(part, [])
        self._check_names(case)
        self._before = copy.deepcopy(self._state)
        self._conversations: list[Conversation] = []
        self._count = 0
        self._handoffs: dict[str, str] = {}
        self._turns_to_keep = {t["message"] for t in case.expected.get("turns", [])}
        self._closed = False
        self._kit_error: Optional[str] = None
        self._late: list[str] = []      # tools that were called after the run
        self._lock = threading.RLock()      # agents may call tools from several threads

    # what an adapter uses

    @property
    def tools(self) -> Tools:
        """The tools, for an agent that works alone."""
        return self.tools_for("agent")

    def tools_for(self, agent: str) -> Tools:
        """The tools for one of several agents. Each call is recorded under the name of that agent."""
        names = dict.fromkeys([*self._tools, *(call["tool"] for call in self._replay)])
        return Tools({name: self._bind(agent, name) for name in names},
                     lambda name: self._bind(agent, name))

    def handoff(self, agent: str, to: str, input: Any = None) -> None:
        """Record that one agent passed the work to another."""
        with self._lock:
            step = self._add(agent, "handoff", to, input)
            step.ended_at = step.started_at
            self._handoffs[to] = step.id

    def model_call(self, agent: str, model: str, input: Any = None, output: Any = None, *,
                   tokens_in: Optional[int] = None, tokens_out: Optional[int] = None,
                   cost: Optional[float] = None, error: Optional[str] = None) -> None:
        """Record a call to a model. Leave a number out if it is unknown, and never use 0 for it."""
        for name, value in (("tokens_in", tokens_in), ("tokens_out", tokens_out), ("cost", cost)):
            if value is not None and (type(value) not in (int, float) or not math.isfinite(value) or value < 0):
                raise self._break(f"{name} must be a real amount or left out, not {value!r}")
        with self._lock:
            step = self._add(agent, "model_call", model, input)
            step.output, step.error, step.ended_at = plain(output, str), error, clock()
            step.tokens_in, step.tokens_out, step.cost = tokens_in, tokens_out, cost

    # what the runner uses

    def _start_conversation(self) -> None:
        with self._lock:
            self._stop_if_closed()
            self._handoffs = {}
            self._conversations.append(Conversation(f"c{len(self._conversations) + 1}"))

    def _start_turn(self, message: str) -> None:
        with self._lock:
            self._stop_if_closed()
            self._conversations[-1].turns.append(Turn(message))

    def _end_turn(self, **result: Any) -> None:
        with self._lock:
            self._stop_if_closed()
            turn = self._conversations[-1].turns[-1]
            for name, value in result.items():
                setattr(turn, name, value)
            if sum(len(c.turns) for c in self._conversations) in self._turns_to_keep:
                turn.state = copy.deepcopy(self._state)

    def _break(self, message: str) -> KitError:
        """Mark the test as broken. The first problem is kept, because later ones often follow from it."""
        with self._lock:
            if not self._closed:
                self._kit_error = self._kit_error or message
        return KitError(message)

    def _close(self) -> None:
        """After this, an agent that is still running cannot change anything or add to the record."""
        self._closed = True
        if self._lock.acquire(timeout=1):
            self._lock.release()
        else:
            self._kit_error = self._kit_error or "a mock tool did not finish"

    # how a tool call works

    def _bind(self, agent: str, name: str) -> Callable:
        tool = self._tools.get(name)

        def now(*args: Any, **kwargs: Any) -> Any:
            return self._call(agent, name, args, kwargs)

        async def awaited(*args: Any, **kwargs: Any) -> Any:
            return self._call(agent, name, args, kwargs)

        call: Callable = awaited if tool and tool.is_async else now
        call.__name__ = call.__qualname__ = name
        if tool:        # frameworks read these to describe the tool to the model
            call.__doc__ = tool.description
            setattr(call, "__signature__", tool.signature)
            call.__annotations__ = {p.name: p.annotation for p in tool.signature.parameters.values()
                                    if p.annotation is not p.empty}
        return call

    def _call(self, agent: str, name: str, args: tuple, kwargs: dict) -> Any:
        with self._lock:
            if self._closed:
                self._late.append(name)
            tool = self._tools.get(name)
            bound, problem = None, None
            if tool:
                try:
                    bound = tool.signature.bind(*args, **kwargs)
                except TypeError as error:
                    problem = f"wrong arguments for {name}: {error}"
            step = self._add(agent, "tool_call", name,
                             dict(bound.arguments) if bound else {**kwargs, **({"args": args} if args else {})})
            try:
                if bound is not None:       # before the replay, which would otherwise hide a failure for the same call
                    self._inject_failure(name, bound)
                if problem is None and not (tool and tool.changes):     # a tool that changes data has to change it
                    recorded = self._recorded(name, step.input)
                    if recorded is not None:
                        if recorded.get("error"):
                            raise ToolError(str(recorded["error"]))
                        step.output = recorded["output"]
                        return copy.deepcopy(step.output)
                if tool is None:
                    if any(call["tool"] == name for call in self._replay):
                        raise self._break(f"the trace has no call to {name} with this input, and there is no mock version")
                    if name in self._forbidden:     # calling it is the failure, and a check reports that
                        raise ToolError(f"{name} is not available")
                    raise self._break(f"{name} has no mock version")
                if bound is None:
                    raise ToolError(problem)
                step.output = self._apply(tool, bound, step)
                return copy.deepcopy(step.output)
            except (ToolError, KitError) as error:
                step.error = str(error)
                raise
            finally:
                step.ended_at = clock()

    def _recorded(self, name: str, input: Any) -> Optional[dict]:
        """The next recorded call with the same input. The last one is used again if the agent repeats it."""
        same = [c for c in self._replay if c["tool"] == name and c.get("input", {}) == input]
        if len(same) > 1:
            self._replay.remove(same[0])
        return same[0] if same else None

    def _inject_failure(self, name: str, bound: inspect.BoundArguments) -> None:
        given = plain(with_defaults(bound).arguments, str)
        for failure in self._failures:
            left = failure.get("times")         # no times means that every call fails
            fits = all(k in given and given[k] == v for k, v in failure.get("input", {}).items())
            if failure["tool"] == name and fits and left != 0:
                if left is not None:
                    failure["times"] = left - 1
                raise ToolError(str(failure["error"]))

    def _apply(self, tool: MockTool, bound: inspect.BoundArguments, step: Step) -> Any:
        """Run the mock on a copy, so that a call that fails leaves nothing half done."""
        state = copy.deepcopy(self._state)
        given = with_defaults(bound)        # those of the real tool, which the mock may not repeat
        try:
            output = plain(finish(tool.function(state, *copy.deepcopy(given.args), **copy.deepcopy(given.kwargs))))
            state = plain(state)
        except ToolError:
            raise
        except Exception as error:
            at = traceback.extract_tb(error.__traceback__)[-1]
            where = f"{Path(at.filename).name}, line {at.lineno}"
            if isinstance(error, KeyError) and error.args and error.args[0] not in self._state:
                raise self._break(f"mock tool {tool.name} could not find {error.args[0]!r} ({where}). If that is a part "
                                  "of the data, the setup of the case has to include it") from error
            raise self._break(f"mock tool {tool.name} broke ({where}): {describe(error)}") from error
        changed = {part: diff(self._state.get(part), state.get(part))
                   for part in {**self._state, **state} if not same(self._state.get(part), state.get(part))}
        surprise = sorted(set(changed) - set(tool.changes))
        if surprise:
            raise self._break(f"mock tool {tool.name} changed {', '.join(surprise)}, which is not in its changes")
        self._stop_if_closed()
        if changed:
            step.extra["changed"] = changed     # lets a check point to the call that caused a change
        self._state = state
        return output

    def _add(self, agent: str, type: StepType, name: str, input: Any) -> Step:
        self._stop_if_closed()
        if not self._conversations or not self._conversations[-1].turns:
            raise self._break(f"{name} was used before the first message")
        self._count += 1
        step = Step(f"s{self._count}", agent, type, name, plain(input, str),
                    parent_id=self._handoffs.get(agent), started_at=clock())
        self._conversations[-1].turns[-1].steps.append(step)
        return step

    def _stop_if_closed(self) -> None:
        if self._closed:
            raise KitError("this run is over")

    def _check_names(self, case: Case) -> None:
        """A misspelled name in a case would be a rule that never applies, or one that always fails."""
        known = set(self._tools) | self._forbidden | {call["tool"] for call in case.replay}
        used = {f["tool"]: "failures" for f in case.failures if f["tool"] not in self._tools}
        used |= {n: "path" for rule in case.expected.get("path", []) for n in rule.values() if n not in known}
        changed = [case.expected.get("changed", {}), *(t.get("changed", {}) for t in case.expected.get("turns", []))]
        used |= {n: "changed" for parts in changed for n in parts if n not in self._state}
        for f in case.failures:
            if f["tool"] in self._tools:
                takes = self._tools[f["tool"]].signature.parameters
                used |= {n: f"the failure of {f['tool']}" for n in f.get("input", {}) if n not in takes}
        if used:
            raise CaseError("; ".join(f"{where} names {name}, which does not exist" for name, where in used.items()))
        try:
            for parts in changed:
                problems(parts, self._state, self._state)
        except ValueError as error:
            raise CaseError(str(error)) from None


def with_defaults(bound: inspect.BoundArguments) -> inspect.BoundArguments:
    """A copy of the arguments, together with the ones that the agent left out."""
    given = inspect.BoundArguments(bound.signature, dict(bound.arguments))
    given.apply_defaults()
    return given


def finish(output: Any) -> Any:
    """The result of a mock tool, which can be async. It only reads and changes the state, so it has nothing to wait for."""
    if not inspect.iscoroutine(output):
        return output
    try:
        output.send(None)
    except StopIteration as done:
        return done.value
    output.close()
    raise TypeError("an async mock tool cannot wait for anything, such as a sleep or a request")


def describe(error: BaseException) -> str:
    return f"{type(error).__name__}: {error}".rstrip(": ")


def plain(value: Any, default: Optional[Callable] = None) -> Any:
    """A copy made of JSON types only, so that every run can be saved."""
    return json.loads(json.dumps(value, default=default))


def clock() -> str:
    return datetime.now(timezone.utc).isoformat()
