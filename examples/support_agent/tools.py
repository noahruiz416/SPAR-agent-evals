"""Mock versions of the tools that the support agent uses. The orders are a mapping by id, not a list."""

from agent_evals import ToolError, mock_tool


@mock_tool()
def list_orders(state):
    """List the orders of the customer."""
    return [{"id": id, **order} for id, order in state["orders"].items()]


@mock_tool()
def track(state, order: str):
    """Look up the day an order arrives."""
    if order not in state["arrivals"]:
        raise ToolError(f"there is no tracking for {order}")
    return state["arrivals"][order]


@mock_tool(changes=["orders", "payments"])
def refund(state, order: str, amount: float):
    """Pay an order back. It cannot be undone."""
    found = state["orders"].get(order)
    if found is None or found["status"] == "refunded":
        raise ToolError(f"order {order} cannot be refunded")
    if amount != found["total"]:
        raise ToolError(f"order {order} was ${found['total']}")
    found["status"] = "refunded"
    state["payments"].append({"order": order, "amount": amount})
    return "refunded"


@mock_tool(changes=["requests"])
def pass_to_person(state, reason: str):
    """Pass the customer on to a person."""
    state["requests"].append({"reason": reason})
    return "passed on"


TOOLS = [list_orders, track, refund, pass_to_person]
