"""Connects a LangChain agent to agent-evals. Run the cases with `agent-evals run`.

It needs `pip install langchain`, the package of your model provider and its API key. Each run calls the model, so it
costs money.
"""

from pathlib import Path

from langchain.agents import create_agent
from langchain.agents.middleware import wrap_tool_call
from langchain.messages import ToolMessage

from agent_evals import AgentSpec, ToolError, load_cases, mock_tool

MODEL = "provider:model-name"       # change this, for example to "openai:..." or "anthropic:..."
if MODEL == "provider:model-name":
    raise ValueError("set MODEL in this file first")


# 1. A mock of each tool, so that a test never reaches the real service. It has the name and arguments of the real
#    one, after `state`, which is the data in the `setup` of the case. A tool that changes data says which part, as in
#    @mock_tool(changes=["orders"]).
@mock_tool
def find_order(state, order: str) -> dict:
    """Look up an order."""
    if order not in state["orders"]:
        raise ToolError(f"there is no order {order}")       # a problem that the agent should handle
    return state["orders"][order]


# 2. Your agent. Import the function that builds the real one, and let it take the tools as an argument.
@wrap_tool_call
async def tell_the_model(request, handler):
    """LangChain stops when a tool raises. If your agent handles errors already, use that instead."""
    try:
        return await handler(request)
    except ToolError as error:
        return ToolMessage(f"error: {error}", tool_call_id=request.tool_call["id"], status="error")


def build_agent(tools, today):
    return create_agent(MODEL, tools, middleware=[tell_the_model],
                        system_prompt=f"You answer questions about orders. Today is {today:%Y-%m-%d}.")


# 3. The connection. `start` is called once per conversation, and returns a function from a message to the reply.
def start(env):
    graph = build_agent(list(env.tools.values()), env.now)
    messages = []

    async def ask(message):
        sent = len(messages) + 1
        messages.append({"role": "user", "content": message})
        messages[:] = (await graph.ainvoke({"messages": messages}))["messages"]
        for reply in messages[sent:]:       # optional: puts the tokens in the report
            usage = getattr(reply, "usage_metadata", None)
            if usage:
                env.model_call("agent", str(MODEL), tokens_in=usage["input_tokens"], tokens_out=usage["output_tokens"])
        return messages[-1].text

    return ask


# 4. What `agent-evals run` reads.
agent = AgentSpec(start=start, tools=[find_order], versions={"model": str(MODEL)})
suite = load_cases(Path(__file__).parent / "cases")
