"""The run record: what happened when an agent ran, in one format for any framework.

Adapters write it. Checks and reports read it. Standard library only.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Iterator, Literal, Optional

SCHEMA_VERSION = "0.1"

StepType = Literal["model_call", "tool_call", "handoff"]
Origin = Literal["test", "production"]
ReplyStatus = Literal["done", "waiting_for_approval"]


def parsed(text: str) -> Any:
    """The mapping or list in a JSON text, or None if it is another kind of text."""
    if not text.lstrip().startswith(("{", "[")):
        return None
    try:
        return json.loads(text)
    except (ValueError, RecursionError):
        return None


@dataclass
class Step:
    """One thing an agent did."""

    id: str
    agent: str
    type: StepType
    name: str                           # tool, model, or agent handed off to
    input: Any = None
    output: Any = None
    error: Optional[str] = None         # what the agent was told went wrong
    parent_id: Optional[str] = None     # the step that started this one
    started_at: Optional[str] = None    # ISO 8601
    ended_at: Optional[str] = None
    tokens_in: Optional[int] = None     # model calls only, None if unknown
    tokens_out: Optional[int] = None
    cost: Optional[float] = None        # in US dollars
    extra: dict[str, Any] = field(default_factory=dict)  # framework-specific data


@dataclass
class Turn:
    """One user message, the reply, and the steps in between."""

    input: str
    output: Optional[str] = None        # None if the agent never replied
    steps: list[Step] = field(default_factory=list)
    error: Optional[str] = None         # why there is no reply, e.g. a crash or a timeout
    status: Optional[ReplyStatus] = None    # None if there is no reply or it is unknown
    data: Any = None                    # structured output, if the agent returned any
    time: Optional[str] = None          # when the message was sent, in a trace that says so
    state: Optional[dict[str, Any]] = None  # the data after this turn, only if the case has something to say about it


@dataclass
class Conversation:
    id: str
    turns: list[Turn] = field(default_factory=list)


@dataclass
class Run:
    """One attempt at one case, or one production session."""

    id: str
    source: Origin
    conversations: list[Conversation]
    case_id: Optional[str] = None       # None for production
    attempt: int = 1
    before: Optional[dict[str, Any]] = None  # environment state, None if unknown
    after: Optional[dict[str, Any]] = None
    versions: dict[str, str] = field(default_factory=dict)  # model, prompt, tools...
    kit_error: Optional[str] = None     # the kit broke, which says nothing about the agent
    # what the trace source could not get: tool_calls, tool_inputs, tool_outputs, tool_errors, model_calls or replies
    missing: list[str] = field(default_factory=list)
    seconds: Optional[float] = None     # how long the whole run took, None if unknown
    schema_version: str = SCHEMA_VERSION

    def __post_init__(self) -> None:
        seen: set[str] = set()
        for step in self.steps():
            if step.id in seen:
                raise ValueError(f"duplicate step id: {step.id}")
            if step.parent_id is not None and step.parent_id not in seen:
                raise ValueError(f"step {step.id}: parent {step.parent_id} must come first")
            seen.add(step.id)

    def steps(self) -> Iterator[Step]:
        """Every step in order, across all conversations and turns."""
        for conversation in self.conversations:
            for turn in conversation.turns:
                yield from turn.steps

    def tool_calls(self, name: Optional[str] = None) -> list[Step]:
        return [s for s in self.steps()
                if s.type == "tool_call" and (name is None or s.name == name)]

    def total(self, name: Literal["tokens_in", "tokens_out", "cost"]) -> Optional[float]:
        """Sum over model calls. None if any call did not report it, so that a missing value does not look like 0."""
        values = [getattr(s, name) for s in self.steps() if s.type == "model_call"]
        if not values or None in values:
            return None
        return sum(values)

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)

    @classmethod
    def from_json(cls, text: str) -> "Run":
        return cls.from_dict(json.loads(text))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Run":
        found = data.get("schema_version")
        if found != SCHEMA_VERSION:
            raise ValueError(f"schema version {found} is not supported, expected {SCHEMA_VERSION}")
        conversations = [Conversation(c["id"], [Turn(**{**t, "steps": [Step(**s) for s in t["steps"]]}) for t in c["turns"]])
                         for c in data["conversations"]]
        return cls(**{**data, "conversations": conversations})
