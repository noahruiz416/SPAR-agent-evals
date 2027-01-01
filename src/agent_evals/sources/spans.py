"""Turn OpenInference spans into turns. LangChain, Google ADK and many other frameworks send these to Phoenix.

One trace is one message from the user and everything the agent did to answer it. Traces with the same `session.id`
are one conversation.
"""

from __future__ import annotations

import json
from collections import defaultdict
from typing import Any, Iterable, Iterator, Optional

Span = dict[str, Any]       # flat, with keys such as "attributes.input.value"


def is_span(record: Any) -> bool:
    return isinstance(record, dict) and "span_kind" in record


def turns(spans: Iterable[dict]) -> Iterator[dict]:
    """One turn for each trace, in the format that docs/traces.md describes."""
    traces: dict[str, list[Span]] = defaultdict(list)
    for span in spans:
        span = flatten(span)
        traces[span["context.trace_id"]].append(span)
    for trace_id, found in traces.items():
        yield turn(trace_id, sorted(found, key=lambda s: s["start_time"]))


def turn(trace_id: str, spans: list[Span]) -> dict:
    by_id = {s["context.span_id"]: s for s in spans}
    root = next((s for s in spans if s.get("parent_id") not in by_id), spans[0])
    models = [s for s in spans if s["span_kind"] == "LLM" and not inside_a_model_call(s, by_id)]
    asked = [call for s in models for call in tool_calls(s)]
    steps = [tool_step(s, asked) if s["span_kind"] == "TOOL" else model_step(s)
             for s in spans if s["span_kind"] == "TOOL" or s in models]
    for step in steps:
        step["agent"] = agent_of(by_id[step["id"]], by_id)
    record = {
        "session_id": next((str(s["attributes.session.id"]) for s in spans if s.get("attributes.session.id")), trace_id),
        "time": root["start_time"], "input": what_was_asked(root, spans), "steps": steps,
        # a tool that the model asked for and that has no span of its own. Nobody knows if it ran
        "missing": ["tool_calls"] if asked else [],
        "versions": {"model": name for s in models if (name := s.get("attributes.llm.model_name"))}}     # noqa: B035, the last one counts
    if root.get("status_code") == "ERROR":
        return {**record, "output": None, "error": error_of(root)}
    reply = what_was_replied(root, models)
    return record if reply is None else {**record, "output": reply}     # without it, the reply is listed as missing


# the message and the reply

def what_was_asked(root: Span, spans: list[Span]) -> str:
    """The root often holds the state of a framework. The messages to the model are the same everywhere."""
    text = plain_text(root, "input")
    for span in spans if text is None else ():
        said = [m for m in messages(span, "input") if m["role"] in ("user", "human") and m["text"]]
        if said:
            return said[-1]["text"]
    return text if text is not None else str(root.get("attributes.input.value") or "")


def what_was_replied(root: Span, models: list[Span]) -> Optional[str]:
    text = plain_text(root, "output")
    for span in reversed(models) if text is None else ():
        said = [m["text"] for m in messages(span, "output") if m["text"]]
        if said:
            return said[-1]
    return text if text is not None else root.get("attributes.output.value")


def plain_text(span: Span, side: str) -> Optional[str]:
    value = span.get(f"attributes.{side}.value")
    return value if isinstance(value, str) and not isinstance(parse(value), (dict, list)) else None


def messages(span: Span, side: str) -> list[dict]:
    """OpenInference numbers the messages, and the parts of a message that is more than text."""
    found = []
    for message in numbered(span, f"attributes.llm.{side}_messages."):
        parts = [message.get("message.content"),
                 *(p.get("message_content.text") for p in numbered(message, "message.contents."))]
        found.append({"role": message.get("message.role"), "text": "\n".join(p for p in parts if isinstance(p, str) and p)})
    return found


# the steps

def tool_step(span: Span, asked: list[dict]) -> dict:
    name = span.get("attributes.tool.name") or span["name"]
    step = {"id": span["context.span_id"], "type": "tool_call", "name": name, "started_at": span["start_time"],
            "ended_at": span.get("end_time")}
    given = parse(span.get("attributes.input.value"))
    call = the_call(span, name, asked)
    if isinstance(given, dict):
        step["input"] = given
    elif call:                      # some frameworks only log the value of a single argument, without its name
        step["input"] = call["input"]
    elif given is not None:
        step["input"] = {"input": given}
    if span.get("status_code") == "ERROR":
        step["error"] = error_of(span)
    elif "attributes.output.value" in span:
        step["output"] = unwrap(parse(span["attributes.output.value"]))
    return step


def the_call(span: Span, name: str, asked: list[dict]) -> Optional[dict]:
    """What the model asked for: the call with the same ID, or else the first one for this tool that is left."""
    ids = {span.get(k) for k in ("attributes.tool.id", "attributes.tool_call.id", "attributes.metadata.lc_tool_call_id")}
    same = [c for c in asked if c["name"] == name]
    call = next((c for c in same if c["id"] is not None and c["id"] in ids), next(iter(same), None))
    if call:
        asked.remove(call)
    return call


def tool_calls(span: Span) -> list[dict]:
    found = []
    for message in numbered(span, "attributes.llm.output_messages."):
        for call in numbered(message, "message.tool_calls."):
            given = parse(call.get("tool_call.function.arguments"))
            found.append({"id": call.get("tool_call.id"), "name": call.get("tool_call.function.name"),
                          "input": given if isinstance(given, dict) else {}})
    return found


def unwrap(output: Any) -> Any:
    """What the tool returned, without the message that LangChain or ADK puts around it."""
    if isinstance(output, dict) and output.get("type") == "tool" and isinstance(output.get("data"), dict):
        return parse(output["data"].get("content"))
    if isinstance(output, dict) and set(output) == {"id", "name", "response"}:
        return output["response"]
    return output


def model_step(span: Span) -> dict:
    step = {"id": span["context.span_id"], "type": "model_call", "started_at": span["start_time"],
            "name": span.get("attributes.llm.model_name") or span["name"], "ended_at": span.get("end_time"),
            "tokens_in": span.get("attributes.llm.token_count.prompt"),
            "tokens_out": span.get("attributes.llm.token_count.completion"), "cost": span.get("attributes.llm.cost.total")}
    if span.get("status_code") == "ERROR":
        step["error"] = error_of(span)
    return step


def ancestors(span: Span, by_id: dict[str, Span]) -> Iterator[Span]:
    seen = set()
    while (parent := span.get("parent_id")) in by_id and parent not in seen:
        seen.add(parent)
        span = by_id[parent]
        yield span


def inside_a_model_call(span: Span, by_id: dict[str, Span]) -> bool:
    """A framework and the client of a provider can both log the same call. It should not be counted twice."""
    return any(s["span_kind"] == "LLM" for s in ancestors(span, by_id))


def agent_of(span: Span, by_id: dict[str, Span]) -> str:
    return next((s.get("attributes.agent.name") or s["name"] for s in ancestors(span, by_id) if s["span_kind"] == "AGENT"),
                "agent")


def error_of(span: Span) -> str:
    """The message of the exception, without its traceback."""
    raised = next((v for k, v in span.items() if k.startswith("events.") and k.endswith("exception.message") and v), None)
    return str(raised or (span.get("status_message") or "").split("Traceback")[0].strip() or "unknown error")


# the format

def flatten(value: Any, key: str = "") -> Span:
    """Exports nest attributes in different ways. Here they all become one level."""
    if not isinstance(value, (dict, list)) or not value:
        return {key: value}
    flat: Span = {}
    for k, v in value.items() if isinstance(value, dict) else enumerate(value):
        flat.update(flatten(v, f"{key}.{k}" if key else str(k)))
    return flat


def numbered(flat: Span, prefix: str) -> list[Span]:
    """The items under keys such as `prefix.0.rest`, in order."""
    items: dict[int, Span] = defaultdict(dict)
    for key, value in flat.items():
        if key.startswith(prefix):
            number, _, rest = key[len(prefix):].partition(".")
            if number.isdigit():
                items[int(number)][rest] = value
    return [items[i] for i in sorted(items)]


def parse(value: Any) -> Any:
    """The data in a JSON text. Other text stays as it is."""
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except ValueError:
        return value
