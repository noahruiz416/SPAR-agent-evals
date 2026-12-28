"""Writes one line for each message to a file, with every tool call. A real product would send this to Phoenix or
another tracing tool instead."""

import json
from datetime import datetime, timezone
from pathlib import Path

from .agent import Chat


def ask_and_log(chat: Chat, text: str, session: str, file: Path) -> str:
    time, before = datetime.now(timezone.utc).isoformat(), len(chat.messages) + 1
    reply = chat.ask(text)
    new = chat.messages[before:]
    results = {m.tool_call_id: m for m in new if m.type == "tool"}
    steps = [{"type": "tool_call", "name": c["name"], "input": c["args"], **outcome(results[c["id"]])}
             for m in new if m.type == "ai" for c in m.tool_calls]
    line = {"session_id": session, "time": time, "input": text, "output": reply, "steps": steps}
    with file.open("a", encoding="utf-8") as log:
        log.write(json.dumps(line) + "\n")
    return reply


def outcome(result) -> dict:
    if result.status == "error":
        return {"error": result.text.removeprefix("error: ")}
    try:
        return {"output": json.loads(result.text)}
    except ValueError:
        return {"output": result.text}
