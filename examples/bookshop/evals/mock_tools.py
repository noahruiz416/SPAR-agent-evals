"""A mock of each tool. `like` takes the arguments and the description from the real one, and complains if they differ."""

from agent_evals import ToolError, mock_tool
from bookshop.shop import Shop


@mock_tool(like=Shop.list_orders)
def list_orders(state):
    return state["orders"]


@mock_tool(like=Shop.search_books)
def search_books(state, title):
    return [book for book in state["books"] if title.lower() in book["title"].lower()]


@mock_tool(like=Shop.cancel_order, changes=["orders"])
def cancel_order(state, order_number):
    found = next((o for o in state["orders"] if o["order"] == order_number), None)
    if found is None:
        raise ToolError(f"{order_number} is not an order number. Call list_orders to find it")
    if found["status"] != "open":
        raise ToolError(f"order {order_number} is {found['status']}, so it cannot be cancelled")
    found["status"] = "cancelled"
    return "cancelled"


TOOLS = [list_orders, search_books, cancel_order]
