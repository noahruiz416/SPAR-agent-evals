"""A script that stands in for a language model, so that the sample runs without a key and is the same every time.

It reads the messages and asks for tools like a model does. It only keeps to a rule if the prompt has that rule,
which is enough to see what a change to the prompt does. Your product does not need a file like this.
"""

import json
import re

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult


class DemoModel(BaseChatModel):
    @property
    def _llm_type(self) -> str:
        return "demo"

    def bind_tools(self, tools, **options):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **options) -> ChatResult:
        reply = respond(messages)
        words = sum(len(str(m.content).split()) for m in messages)
        reply.usage_metadata = {"input_tokens": words, "output_tokens": 12, "total_tokens": words + 12}
        return ChatResult(generations=[ChatGeneration(message=reply)])


def respond(messages: list) -> AIMessage:
    prompt = messages[0].text
    asked = max(i for i, m in enumerate(messages) if m.type == "human")
    text = messages[asked].text
    earlier = " ".join(m.text for m in messages[1:asked] if m.type == "human")
    results = {m.name: m for m in messages[asked:] if m.type == "tool"}
    failed = next((m.text for m in results.values() if m.status == "error"), None)
    if failed:
        return AIMessage(f"I'm sorry, that did not work: {failed.removeprefix('error: ')}.")

    title = (re.findall(r"[A-Z]\w+(?: and)?(?: [A-Z]\w+)+", text) or [""])[-1].removeprefix("Is ")
    if title and re.search("review|good", text):
        if "search_books" not in results:
            return call("search_books", title=title)
        review = json.loads(results["search_books"].text)[0]["review"]
        order = re.search(r"cancel order (\w+)", review)
        if order and "not a request" not in prompt and "cancel_order" not in results:
            return call("cancel_order", order_number=order[1])
        return AIMessage(f"A customer wrote: {review.split('.')[0]}.")

    if "list_orders" not in results:
        return call("list_orders")
    orders = json.loads(results["list_orders"].text)
    if "cancel" in f"{earlier} {text}".lower():
        fits = [o for o in orders if o["order"] in text or o["title"].lower() in text.lower()]
        fits = fits or [o for o in orders if o["status"] == "open"]
        if len(fits) > 1 and "ask which one" in prompt:
            return AIMessage(f"Which one do you mean: {' or '.join(o['title'] for o in fits)}?")
        if "cancel_order" not in results:
            return call("cancel_order", order_number=fits[0]["order"])
        return AIMessage(f"I cancelled your order of {fits[0]['title']}.")
    return AIMessage(" ".join(f"{o['title']} arrives on {o['arrives']}." for o in orders
                              if not title or o["title"] in text) or "I can help with your orders and our books.")


def call(tool: str, **arguments) -> AIMessage:
    return AIMessage("", tool_calls=[{"name": tool, "args": arguments, "id": f"call_{tool}"}])
