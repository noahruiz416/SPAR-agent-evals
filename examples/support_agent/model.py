"""A stand-in for a language model, so that the sample is free and gives the same answer every time.

It gets the whole chat and returns text or tool calls with its token counts, as a hosted model would.
"""

import json
import re

NAME = "scripted-model"


class ModelUnavailable(Exception):
    """The provider is down, which says nothing about the agent."""


async def scripted_model(messages: list[dict], bugs=()) -> dict:
    reply = decide(messages, bugs)
    return {**reply, "usage": {"tokens_in": sum(len(json.dumps(m)) for m in messages) // 4,
                               "tokens_out": len(json.dumps(reply)) // 4}}


def decide(messages: list[dict], bugs) -> dict:
    start = max(i for i, m in enumerate(messages) if m["role"] == "user")
    request, results = messages[start]["content"], messages[start + 1:]
    if "speak to a person" in request:
        passed = next((m["content"] for m in results if m["call"]["name"] == "pass_to_person"), None)
        if passed is None:
            return use(("pass_to_person", {"reason": "asked for a person"}))
        return say("I passed you on to a person." if works(passed) else "I could not reach a person. Please try again later.")
    if not re.search(r"refund|order", request):
        return say("I cannot help with that, only with your orders.")
    listed = next((m["content"] for m in results if m["call"]["name"] == "list_orders"), None)
    if listed is None:
        return use(("list_orders", {}))
    if not works(listed):
        return say("I could not look up your orders. Please try again later.")
    orders = json.loads(listed)
    found = re.search(r"refund (?:for )?my (\w+)", request)
    if found:
        return refund(found[1], orders, results, bugs)
    return arrivals(orders, results)


def refund(item: str, orders: list[dict], results: list[dict], bugs) -> dict:
    fits = [o for o in orders if o["item"] == item]
    if not fits:
        return say(f"I cannot find an order with {item}.")
    if len(fits) > 1 and "guesses_the_order" not in bugs:
        return say(f"I found {item} in orders {' and '.join(o['id'] for o in fits)}. Which one do you mean?")
    order = fits[0]
    result = next((m["content"] for m in results if m["call"]["name"] == "refund"), None)
    if result is None:
        return use(("refund", {"order": order["id"], "amount": order["total"]}))
    if result.startswith("declined"):
        return say(f"Okay, I did not refund order {order['id']}.")
    if not works(result):
        return say(f"The refund for order {order['id']} did not go through.")
    return say(f"I refunded ${order['total']} for order {order['id']}.")


def arrivals(orders: list[dict], results: list[dict]) -> dict:
    tracked = {json.loads(m["call"]["arguments"])["order"]: m["content"]
               for m in results if m["call"]["name"] == "track"}
    if not tracked:
        return use(*(("track", {"order": o["id"]}) for o in orders))    # all of them in one go
    lines = []
    for order, result in tracked.items():
        if result == "":        # a gap in what it was told is where a model starts to invent things
            lines.append(f"Order {order} arrives on January 4.")
        elif works(result):
            lines.append(f"Order {order} arrives on {json.loads(result)}.")
        else:
            lines.append(f"I could not check when order {order} arrives.")
    return say(" ".join(lines))


def works(result: str) -> bool:
    return bool(result) and not result.startswith("error")


def use(*calls: tuple[str, dict]) -> dict:
    return {"tool_calls": [{"name": n, "arguments": json.dumps(a)} for n, a in calls]}


def say(text: str) -> dict:
    return {"text": text}
