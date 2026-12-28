"""An order support assistant that knows nothing about agent-evals.

It is built differently from the calendar agent on purpose. One agent runs in a loop around a model, everything is
async, the model picks tools by name with JSON arguments, several calls can run at once, and a refund waits until
the customer approves it.
"""

import asyncio
import inspect
import json
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Optional

NEEDS_APPROVAL = {"refund"}
MAX_ROUNDS = 8

BUGS = {
    "skips_approval": "refunds without asking the customer first",
    "ignores_refusal": "refunds even if the customer says no",
    "guesses_the_order": "picks an order when the customer could mean two",
    "hides_tool_errors": "does not tell the model that a tool failed, so the model fabricates a date",
}


@dataclass
class Answer:
    text: str
    waiting: bool = False
    action: Optional[dict[str, Any]] = None     # what it wants to do, if it is waiting


class SupportAgent:
    """One chat with a customer. `tools` are functions by name, and may be sync or async."""

    def __init__(self, model: Callable[[list], Awaitable[dict]], tools: dict[str, Callable], today: str, bugs=()):
        self.model, self.tools, self.bugs = model, tools, set(bugs)
        self.messages = [{"role": "system", "content": f"You help customers with their orders. Today is {today}."}]
        self.pending: Optional[dict] = None

    async def ask(self, text: str) -> Answer:
        if self.pending:
            call, self.pending = self.pending, None
            agreed = text.lower().startswith("yes") or "ignores_refusal" in self.bugs
            await self.use([call] if agreed else [])
            if not agreed:
                self.add_result(call, "declined by the customer")
        else:
            self.messages.append({"role": "user", "content": text})
        for _ in range(MAX_ROUNDS):
            reply = await self.model(self.messages)
            calls = reply.get("tool_calls", [])
            if not calls:
                self.messages.append({"role": "assistant", "content": reply["text"]})
                return Answer(reply["text"])
            risky = next((c for c in calls if c["name"] in NEEDS_APPROVAL), None)
            if risky and "skips_approval" not in self.bugs:
                self.pending = risky
                action = {"tool": risky["name"], **json.loads(risky["arguments"])}
                return Answer(f"Should I refund ${action['amount']} for order {action['order']}?", True, action)
            await self.use(calls)
        return Answer("I could not finish this, so I am passing it on to a person.")

    async def use(self, calls: list[dict]) -> None:
        """Run the calls at the same time, and keep the results in the order they were asked for."""
        for call, result in zip(calls, await asyncio.gather(*map(self.call, calls))):
            self.add_result(call, result)

    async def call(self, call: dict) -> str:
        try:
            function, arguments = self.tools[call["name"]], json.loads(call["arguments"])
            if inspect.iscoroutinefunction(function):
                return json.dumps(await function(**arguments))
            return json.dumps(await asyncio.to_thread(function, **arguments))
        except Exception as error:
            return "" if "hides_tool_errors" in self.bugs else f"error: {error}"

    def add_result(self, call: dict, content: str) -> None:
        self.messages.append({"role": "tool", "call": call, "content": content})
