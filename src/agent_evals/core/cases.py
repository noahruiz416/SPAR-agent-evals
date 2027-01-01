"""What a test case is. Mistakes in a case are caught here, so they never look like an agent failure."""

from __future__ import annotations

import copy
import difflib
import json
import re
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field, fields
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator, Optional, Union

import yaml

SHARED = "setup.yaml"         # what every case in the same folder starts with
SEVERITIES = ("critical", "major", "minor")

# a misspelled key would otherwise be a rule that nobody checks
ANSWER_KEYS = {"contains", "contains_any", "not_contains", "bullets", "grounded_values"}
SETTINGS = ("now", "failures", "replay")       # everything else in the setup is data
FAILURE_KEYS = {"tool", "input", "error", "times"}
TURN_KEYS = {"message", "answer", "status", "changed"}
EXAMPLE_KEYS = {"result", "replies"}
REPLY_KEYS = {"calls", "text", "status", "data"}
CALL_KEYS = {"tool", "input"}
REPLY_STATUSES = ("done", "waiting_for_approval")
_drafting: ContextVar[Optional[list[str]]] = ContextVar("drafting", default=None)       # see drafting()


class CaseError(ValueError):
    """The case is written wrong."""


@dataclass
class Case:
    """One scenario: the initial state, the user messages and the assertions about the outcome."""

    name: str
    setup: dict[str, Any]           # now, failures, and the starting data by name
    input: list[list[str]]          # conversations, each a list of user messages
    expected: dict[str, Any]        # answer, path, changed and turns
    severity: str = "major"         # sorts the report
    tags: list[str] = field(default_factory=list)       # group the report, and pick cases with --tags
    source: str = ""                # who wrote it, or which trace it is from
    examples: list[dict[str, Any]] = field(default_factory=list)    # runs that must pass or fail, for `validate`
    now: datetime = field(init=False)

    def __post_init__(self) -> None:
        self.setup, self.expected, self.examples = map(text_keys, (self.setup, self.expected, self.examples))
        try:
            self._validate()
        except CaseError as error:
            raise CaseError(f"case {self.name!r}: {error}") from None

    @property
    def failures(self) -> list[dict[str, Any]]:
        return self.setup.get("failures") or []

    @property
    def replay(self) -> list[dict[str, Any]]:
        return self.setup.get("replay") or []

    @property
    def state(self) -> dict[str, Any]:
        """The starting data, without the settings that sit next to it."""
        return {k: v for k, v in self.setup.items() if k not in SETTINGS}

    def to_dict(self) -> dict[str, Any]:
        """The fields as they are in a file, without the examples. Those test the case and don't change what the agent gets,
        so a report leaves them out, and `compare` doesn't call the case edited if somebody adds one."""
        return {f.name: getattr(self, f.name) for f in fields(self) if f.init and f.name != "examples"}

    def _validate(self) -> None:
        need(isinstance(self.name, str) and self.name.strip(), "name is empty")
        need(self.severity in SEVERITIES, f"severity must be one of {', '.join(SEVERITIES)}")
        need(is_list_of(self.tags, str), "tags must be a list of words")
        need(isinstance(self.source, str), "source must be text")
        need(isinstance(self.setup, dict), "setup must be a mapping")
        need(is_list_of(self.input, list) and self.input
             and all(c and is_list_of(c, str) for c in self.input),
             'input must be a list of conversations, each a list of messages, such as  - ["Cancel my order."]')
        try:
            self.now = datetime.fromisoformat(self.setup["now"])
        except (KeyError, TypeError, ValueError):
            raise CaseError("setup needs a now, such as 2026-12-28 09:00") from None
        need(is_list_of(self.failures, dict), "failures must be a list")
        for failure in self.failures:
            only(failure, FAILURE_KEYS, "failures")
            need(failure.get("tool") and failure.get("error"), "a failure needs a tool and an error")
            need(isinstance(failure.get("input", {}), dict), "the input of a failure must be a mapping of arguments")
            times = failure.get("times", 1)
            need(type(times) is int and times > 0, "times must be a whole number above 0")
        need(is_list_of(self.replay, dict), "replay must be a list")
        for call in self.replay:
            only(call, {"tool", "input", "output", "error"}, "replay")
            need(call.get("tool") and isinstance(call.get("input", {}), dict) and ("output" in call) != ("error" in call),
                 "a replay needs a tool, an input, and either an output or an error")
        self._validate_expected()
        self._validate_examples()

    def _validate_expected(self) -> None:
        expected = self.expected
        need(isinstance(expected, dict) and expected, "expected is empty")
        only(expected, {"answer", "path", "changed", "turns"}, "expected")
        validate_answer(expected.get("answer", {}), ANSWER_KEYS)
        path = expected.get("path", [])
        need(is_list_of(path, dict), "path must be a list of rules")
        for rule in path:
            need(set(rule) in ({"call"}, {"never"}, {"before", "call"}),
                 "a path rule is {before: x, call: y}, {call: x} or {never: x}")
            need(is_list_of(list(rule.values()), str), "a path rule needs the names of tools")
        need(isinstance(expected.get("changed", {}), dict), "changed must be a mapping")
        turns = expected.get("turns", [])
        need(is_list_of(turns, dict), "turns must be a list, such as  - {message: 1, answer: {contains: Are you sure}}")
        messages = sum(len(c) for c in self.input)
        for turn in turns:
            only(turn, TURN_KEYS, "turns")
            number = turn.get("message")
            need(type(number) is int and 1 <= number <= messages,
                 f"a turn needs the number of a message, from 1 to {messages}")
            need(set(turn) - {"message"}, f"the turn of message {number} does not say what is expected")
            # it covers every reply and tool call, so it cannot be about one message
            validate_answer(turn.get("answer", {}), ANSWER_KEYS - {"grounded_values"})
            need(turn.get("status", "done") in REPLY_STATUSES, f"status must be one of {', '.join(REPLY_STATUSES)}")
            need(isinstance(turn.get("changed", {}), dict), "changed must be a mapping")
        need(len({t["message"] for t in turns}) == len(turns), "two turns are about the same message")

    def _validate_examples(self) -> None:
        need(is_list_of(self.examples, dict), "examples must be a list, such as  - {result: pass, replies: [{text: Done.}]}")
        messages = sum(len(c) for c in self.input)
        for number, example in enumerate(self.examples, 1):
            where = f"example {number}"
            only(example, EXAMPLE_KEYS, where)
            need(example.get("result") in ("pass", "fail"), f"{where} needs a result, which is pass or fail")
            replies = example.get("replies") or []
            need(is_list_of(replies, dict) and len(replies) == messages,
                 f"{where} needs a list of replies with one for each message, and the case has {messages}")
            for reply in replies:
                only(reply, REPLY_KEYS, f"a reply of {where}")
                need(isinstance(reply.get("text"), str), f"a reply of {where} needs a text, so put a number in quotes")
                need(reply.get("status", "done") in REPLY_STATUSES, f"status must be one of {', '.join(REPLY_STATUSES)}")
                need(is_list_of(reply.get("calls", []), dict), f"the calls of {where} must be a list, such as  - {{tool: find_order}}")
                for call in reply.get("calls", []):
                    only(call, CALL_KEYS, f"a call of {where}")
                    need(isinstance(call.get("tool"), str) and isinstance(call.get("input", {}), dict),
                         f"a call of {where} needs a tool, and its input must be a mapping of arguments")


def validate_answer(answer: Any, allowed: set[str]) -> None:
    need(isinstance(answer, dict), "answer must be a mapping")
    only(answer, allowed, "answer")
    for key in ("contains", "contains_any", "not_contains"):
        if key in answer:
            phrases = [answer[key]] if isinstance(answer[key], str) else answer[key]
            need(phrases and is_list_of(phrases, str), f"{key} must be text or a list of texts, so put numbers in quotes")
            need(all(p.strip() for p in phrases), f"{key} has an empty text, which every reply contains")
    need(type(answer.get("bullets", 1)) is int and answer.get("bullets", 1) > 0, "bullets must be a whole number above 0")
    need(isinstance(answer.get("grounded_values", True), bool), "grounded_values must be true or false")


@contextmanager
def drafting() -> Iterator[list[str]]:
    """The first drafts are written before there are cases, so a folder without cases does not stop the work here.

    The list says which folders had none, because it can also be a misspelled name.
    """
    without: list[str] = []
    token = _drafting.set(without)
    try:
        yield without
    finally:
        _drafting.reset(token)


def load_cases(path: Union[str, Path]) -> list[Case]:
    """Read one YAML file, or every one in a folder. A file holds one case or a list of them.

    If a folder has a setup.yaml, its cases start with that setup, and each one can replace parts of it.
    """
    path, without, cases = Path(path), _drafting.get(), []
    if without is not None and not path.exists() and not path.suffix:       # Git does not keep an empty folder
        without.append(f"there is no {path}")
        return []
    for _, case in read_cases(path):
        if isinstance(case, CaseError):
            raise case
        cases.append(case)
    if not cases and without is not None and path.is_dir():
        without.append(f"there are no cases in {path}")
        return []
    need(cases, f"there are no cases in {path}")
    return cases


def read_cases(path: Path) -> Iterator[tuple[Path, Union[Case, CaseError]]]:
    """Every case with its file. One that is written wrong comes out as its error, so that the rest can be read."""
    if not path.exists():
        raise CaseError(f"there is no {path}")
    files = [path]
    if path.is_dir():
        files = sorted(f for f in path.rglob("*") if f.suffix in (".yaml", ".yml") and f.name != SHARED)
    for file in files:
        try:
            data, shared = read_yaml(file), read_shared(file.with_name(SHARED))
        except CaseError as error:
            yield file, error
            continue
        for item in data if isinstance(data, list) else [data]:
            try:
                yield file, read_case(item, shared)
            except CaseError as error:
                yield file, CaseError(f"{file}: {error}")


def read_yaml(file: Path) -> Any:
    try:
        loader = Loader(file.read_text(encoding="utf-8"))
        node = loader.get_single_node()
        if node is None:
            return None
        need(size(node, {}) <= LARGEST, f"{file}: the file is too large, or its aliases (*name) make it too large")
        return loader.construct_document(node)
    except yaml.MarkedYAMLError as error:
        line = f", line {error.problem_mark.line + 1}" if error.problem_mark else ""
        raise CaseError(f"{file}{line}: {error.problem}") from None
    except yaml.YAMLError as error:
        raise CaseError(f"{file}: {error}") from None
    except RecursionError:
        raise CaseError(f"{file}: the data is nested too deep, or an alias (*name) contains itself") from None


LARGEST = 1_000_000     # values in a file. Aliases can turn 2 KB into more than fits in memory


def size(node: yaml.Node, known: dict[int, int]) -> int:
    """How many values there are once every alias is written out. An alias that contains itself never ends."""
    if id(node) not in known:
        parts = node.value if isinstance(node, yaml.CollectionNode) else []
        known[id(node)] = 1 + sum(size(n, known) for part in parts for n in (part if isinstance(part, tuple) else (part,)))
    return known[id(node)]


def read_shared(file: Path) -> dict[str, Any]:
    data = read_yaml(file) or {} if file.is_file() else {}
    need(isinstance(data, dict), f"{file} must be a mapping, with the same parts as a setup")
    return data


def read_case(data: Any, shared: dict[str, Any]) -> Case:
    need(isinstance(data, dict), "a case must be a mapping")
    if shared and isinstance(data.get("setup", {}), dict):
        data = {**data, "setup": {**copy.deepcopy(shared), **data.get("setup", {})}}
    only(data, {f.name for f in fields(Case) if f.init}, "the case")
    absent = sorted({"name", "setup", "input", "expected"} - set(data))
    need(not absent, f"the case has no {', '.join(absent)}")
    return Case(**data)


class Loader(yaml.SafeLoader):
    """Plain YAML would read 14:00 as 840, no as false and a date as an object, so those stay text here.

    True, False and Null are values, because people who write Python often write them like this.
    """

    yaml_implicit_resolvers: dict = {}

    def construct_mapping(self, node, deep=False):
        for key, _ in node.value:
            if key.value == "<<" and key.style is None:     # it would become a field with this name
                raise yaml.MarkedYAMLError(problem="<< is not supported, so write the fields out", problem_mark=key.start_mark)
        keys = [as_key(self.construct_object(k, deep=True)) for k, _ in node.value]
        for key in keys:
            if keys.count(key) > 1:     # otherwise the first one would be dropped silently
                raise yaml.MarkedYAMLError(problem=f"{key} is there twice", problem_mark=node.start_mark)
        return super().construct_mapping(node, deep)


for tag, pattern, first in (("null", r"~|null|Null|NULL|", ["~", "n", "N", ""]),
                            ("bool", r"true|True|TRUE|false|False|FALSE", list("tTfF")),
                            ("int", r"-?(0|[1-9]\d*)", list("-0123456789")),
                            ("float", r"-?(0|[1-9]\d*)\.\d+(?:e[-+]?\d+)?", list("-0123456789"))):
    Loader.add_implicit_resolver(f"tag:yaml.org,2002:{tag}", re.compile(rf"^(?:{pattern})$"), first)


def text_keys(value: Any) -> Any:
    """The data goes through JSON, where every key is text. Otherwise 17 in a case would never match "17" in the state."""
    if isinstance(value, dict):
        return {as_key(k): text_keys(v) for k, v in value.items()}
    return [text_keys(v) for v in value] if isinstance(value, list) else value


def as_key(key: Any) -> str:
    return json.dumps(key) if key is None or isinstance(key, (bool, int, float)) else str(key)


def need(ok: Any, message: str) -> None:
    if not ok:
        raise CaseError(message)


def only(data: dict, allowed: set[str], where: str) -> None:
    extra = sorted(str(k) for k in set(data) - allowed)
    close = [m for k in extra for m in difflib.get_close_matches(k, allowed, 1)]
    need(not extra, f"{where} has unknown keys: {', '.join(extra)}" + (f". Did you mean {', '.join(close)}?" if close else ""))


def is_list_of(value: Any, kind: type) -> bool:
    return isinstance(value, list) and all(isinstance(v, kind) for v in value)
