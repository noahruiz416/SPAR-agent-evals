"""Connects your agent to agent-evals. Run the cases with `agent-evals run`.

It works as it is, with a small placeholder agent that follows fixed rules. Replace parts 1 and 2 with your own.
"""

import re
from pathlib import Path

from agent_evals import AgentSpec, ToolError, load_cases, mock_tool


# 1. A mock of each tool, so that a test never reaches the real service. It has the name and arguments of the real
#    one, after `state`, which is the data in the `setup` of the case. A tool that changes data says which part, as in
#    @mock_tool(changes=["orders"]). If the agent awaits the real tool, use `async def`.
@mock_tool
def find_order(state, order: str):
    """Look up an order."""
    if order not in state["orders"]:
        raise ToolError(f"there is no order {order}")       # a problem that the agent should handle
    return state["orders"][order]


# 2. Your agent. This is called once per conversation, and returns a function that takes a message and returns the
#    reply. It can be async. For many agents one line is enough:
#        return MyAgent(tools=env.tools, today=env.now).ask
def start(env):
    def ask(message):
        order = re.search(r"[A-Z]\d+", message)[0]
        try:
            return f"Order {order} arrives on {env.tools['find_order'](order=order)['arrives']}."
        except ToolError as error:
            return f"I could not look up order {order}: {error}."
    return ask


# 3. What `agent-evals run` reads.
agent = AgentSpec(start=start, tools=[find_order], versions={"agent": "placeholder"})
suite = load_cases(Path(__file__).parent / "cases")
