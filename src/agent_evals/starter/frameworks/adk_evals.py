"""Connects a Google ADK agent to agent-evals. Run the cases with `agent-evals run`.

It needs `pip install google-adk` and an API key for your model. Each run calls the model, so it costs money.
"""

from pathlib import Path

from google.adk.agents import Agent
from google.adk.runners import InMemoryRunner
from google.genai import types

from agent_evals import AgentSpec, ToolError, load_cases, mock_tool

MODEL = "model-name"        # change this, for example to a Gemini model
if MODEL == "model-name":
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
def tell_the_model(tool, args, tool_context, error):
    """ADK stops when a tool raises. If your agent handles errors already, use that instead."""
    return {"error": str(error)} if isinstance(error, ToolError) else None


def build_agent(tools, today):
    return Agent(name="orders", model=MODEL, tools=tools, on_tool_error_callback=tell_the_model,
                 instruction=f"You answer questions about orders. Today is {today:%Y-%m-%d}.")


# 3. The connection. `start` is called once per conversation, and returns a function from a message to the reply.
async def start(env):
    runner = InMemoryRunner(agent=build_agent(list(env.tools.values()), env.now), app_name="evals")
    session = await runner.session_service.create_session(app_name="evals", user_id="user")

    async def ask(message):
        content, reply = types.Content(role="user", parts=[types.Part(text=message)]), ""
        async for event in runner.run_async(user_id="user", session_id=session.id, new_message=content):
            usage = event.usage_metadata
            if usage and not event.partial:     # optional: puts the tokens in the report
                env.model_call("agent", str(MODEL), tokens_in=usage.prompt_token_count,
                               tokens_out=usage.candidates_token_count)
            if event.is_final_response() and event.content:
                reply = "".join(part.text or "" for part in event.content.parts or [])
        return reply

    return ask


# 4. What `agent-evals run` reads.
agent = AgentSpec(start=start, tools=[find_order], versions={"model": str(MODEL)})
suite = load_cases(Path(__file__).parent / "cases")
