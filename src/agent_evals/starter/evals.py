"""The tests for your agent. Run them with `agent-evals run`.

This file works as it is, with a small rule-based placeholder agent. Replace the two parts below with your own.
"""

import re
from pathlib import Path

from agent_evals import AgentSpec, ToolError, baseline, mock_tool, load_cases

FOLDER = Path(__file__).parent


# 1. A mock version of each tool. It has the name and arguments of the real one, after `state`, which is the data
#    of the case. A tool that changes something lists it, as in @mock_tool(changes=["orders"])
@mock_tool
def find_order(state, order: str):
    """Look up an order."""
    if order not in state["orders"]:
        raise ToolError(f"there is no order {order}")       # a problem that the agent should handle
    return state["orders"][order]


# 2. Your agent. This is called once per conversation, and returns a function that takes a message and returns the
#    reply. It can be async. For most agents one line is enough:
#        return MyAgent(tools=env.tools, today=env.now).ask
def start(env):
    def ask(message):
        order = re.search(r"[A-Z]\d+", message)[0]
        try:
            return f"Order {order} arrives on {env.tools['find_order'](order=order)['arrives']}."
        except ToolError as error:
            return f"I could not look up order {order}: {error}."
    return ask


agent = AgentSpec(start=start, tools=[find_order], forbidden=[], versions={"agent": "placeholder"})
suite = baseline.load(FOLDER / "baseline.yaml") + load_cases(FOLDER / "cases")
