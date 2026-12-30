"""The format of a case as JSON Schema, for editors and for programs that write cases.

It only describes the form. `agent-evals validate` also knows the tools and the data, so it finds more.
"""

from __future__ import annotations

from typing import Any

from .core.cases import REPLY_STATUSES, SEVERITIES

TEXT = {"type": "string", "pattern": r"\S"}
PHRASES = {"anyOf": [TEXT, {"type": "array", "minItems": 1, "items": TEXT}]}
MAPPING = {"type": "object"}
STATUS = {"enum": list(REPLY_STATUSES)}


def record(properties: dict[str, Any], required: tuple[str, ...] = (), about: str = "", **more: Any) -> dict[str, Any]:
    return {"type": "object", "additionalProperties": False, "properties": properties,
            **({"required": list(required)} if required else {}), **({"description": about} if about else {}), **more}


def several(items: dict[str, Any], about: str = "", **more: Any) -> dict[str, Any]:
    return {"type": "array", "items": items, **({"description": about} if about else {}), **more}


def about(text: str, schema: dict[str, Any]) -> dict[str, Any]:
    return {**schema, "description": text}


ANSWER = {
    "contains": about("A phrase or a list of phrases that must all be in the reply", PHRASES),
    "contains_any": about("One of these phrases must be in the reply", PHRASES),
    "not_contains": about("None of these phrases can be in the reply", PHRASES),
    "bullets": about("The number of bullets or numbered lines", {"type": "integer", "minimum": 1}),
}
GROUNDED = about("Every number and time must come from the user, a tool or `now`", {"type": "boolean"})
CHANGED = about("The data that must be different, by part. `any` accepts every change. Any other change is a failure", MAPPING)

FAILURE = record({"tool": TEXT, "input": about("Only calls with these arguments fail", MAPPING),
                  "error": about("What the agent is told", TEXT),
                  "times": about("How many calls fail. Without it, all of them do", {"type": "integer", "minimum": 1})}, ("tool", "error"))
REPLAY = record({"tool": TEXT, "input": MAPPING, "output": {}, "error": {}}, ("tool",),
                oneOf=[{"required": ["output"]}, {"required": ["error"]}])
RULES = {"oneOf": [record({"call": about("The agent must call this tool", TEXT)}, ("call",)),
                   record({"never": about("The agent must not call this tool", TEXT)}, ("never",)),
                   record({"before": TEXT, "call": TEXT}, ("before", "call"),
                          "A successful `call` must come before the first `before`")]}
TURN = record({"message": about("The number of the message, from 1 and through all conversations", {"type": "integer", "minimum": 1}),
               "status": STATUS, "answer": record(ANSWER), "changed": CHANGED}, ("message",), minProperties=2)
REPLY = record({"calls": several(record({"tool": TEXT, "input": MAPPING}, ("tool",)), "The tool calls before the reply, in order"),
                "text": about("What the agent says", {"type": "string"}), "status": STATUS,
                "data": about("The structured output of the reply, if a check reads it", {})}, ("text",))

CASE = record({
    "name": about("What is tested, such as cancels_only_the_order_that_was_named", TEXT),
    "severity": {"enum": list(SEVERITIES), "default": "major", "description": "How bad a failure is. It only sorts the report"},
    "tags": several({"type": "string"}, "Group the report, and select cases with --tags"),
    "source": {"type": "string", "description": "Who wrote the case, such as PM, engineer or coding agent"},
    "setup": {
        "type": "object",
        "description": "The starting data. Everything except now, failures and replay is data for the mock tools. A setup.yaml "
                       "in the same folder can have parts of it",
        "properties": {"now": about("The date and time for the agent, such as 2026-12-28 09:00", TEXT),
                       "failures": several(FAILURE, "Tool calls that fail"),
                       "replay": several(REPLAY, "Recorded results of tools. `agent-evals draft` writes this")}},
    "input": several(several({"type": "string"}, minItems=1), "Conversations, each a list of messages from the user", minItems=1),
    "expected": record({"answer": record({**ANSWER, "grounded_values": GROUNDED}, about="Rules for the last reply"),
                        "changed": CHANGED,
                        "path": several(RULES, "Tool calls that must always or never happen"),
                        "turns": several(TURN, "What must be true after a certain message")}, minProperties=1),
    "examples": several(record({"result": {"enum": ["pass", "fail"]},
                                "replies": several(REPLY, "One for each message, through all conversations", minItems=1)},
                               ("result", "replies")),
                        "Runs that the case must accept or reject. `agent-evals validate` plays them without a model"),
}, ("name", "input", "expected"))


def case_schema() -> dict[str, Any]:
    """The schema of a case file, which holds one case or a list of them."""
    return {"$schema": "http://json-schema.org/draft-07/schema#", "title": "A test case for agent-evals",
            "definitions": {"case": CASE}, "if": {"type": "array"},
            "then": {"items": {"$ref": "#/definitions/case"}}, "else": {"$ref": "#/definitions/case"}}
