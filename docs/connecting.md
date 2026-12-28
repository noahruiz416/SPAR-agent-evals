# Connecting an Agent

The kit needs two things: a mock version of each tool, and a function that starts your agent. Both go in `evals/evals.py`, which `agent-evals init` writes for you.

## Frameworks

`agent-evals init --framework langchain` and `--framework adk` write a complete `evals.py` for these two. It has a mock tool, the agent, the history of the conversation, errors from tools and token counts. Set `MODEL` and run it, then import your own agent in place of the one in the file.

Most frameworks take plain functions as tools. The functions in `env.tools` have the name, arguments and description of the real ones, so `list(env.tools.values())` can go straight in. The one thing that often has to change in your agent is that its tools are passed in, and not imported where it is built:

```python
def build_agent(tools):         # your app calls build_agent(REAL_TOOLS), and the tests build_agent(env.tools.values())
    ...
```

## Mock Tools

A mock tool is a test double. It has the name and arguments of the real tool, after `state`, and runs against the in-memory state of the case instead of a real service. It updates that state, so a later call sees the change. The kit uses "mock" in the common, broad sense. In the stricter vocabulary of [Meszaros and Fowler](https://martinfowler.com/articles/mocksArentStubs.html) it is an in-memory fake, because it has working behavior and the resulting state is checked.

```python
from agent_evals import ToolError, mock_tool

@mock_tool
def read_calendar(state, day: str):
    """List the meetings on a day."""
    return [e for e in state["calendar"] if e["when"].startswith(day)]

@mock_tool(changes=["calendar"])
def move_event(state, who: str, to: str):
    """Move a meeting to another time."""
    event = next((e for e in state["calendar"] if e["who"] == who), None)
    if event is None:
        raise ToolError(f"there is no meeting with {who}")
    event["when"] = to
    return "moved"
```

If your real tool is a Python function, `like` saves you from writing its arguments and docstring twice:

```python
@mock_tool(like=calendar.move_event, changes=["calendar"])
def move_event(state, who, to):
    ...
```

The agent then reads exactly what it reads in your product. If the real tool gets another argument later, the mock stops with an error that says so.

- A tool that changes data lists the parts in `changes`. If it changes anything else, the run is an error.
- Raise `ToolError` for a problem that the agent should handle. Any other exception means that the mock tool is broken.
- Mocks do not have to simulate a failure such as a timeout, since a case can inject one under `failures`.
- If the real tool has another name than the function, use `@mock_tool("calendar.move", changes=["calendar"])`.
- Only give the agent tools from `env`. It runs in the same process as the kit, so a real tool that it gets in another way still reaches the real service.
- A tool without a mock version is never passed on to the real one. Calling it is an error, unless it is in `forbidden`.

## The Start Function

`start(env)` is called once per conversation. It returns a function that takes a message and returns the reply, which can be async.

```python
def start(env):
    return MyAgent(tools=env.tools, today=env.now).ask

agent = AgentSpec(start=start, tools=[read_calendar, move_event], forbidden=["delete_event"], max_steps=20)
```

- `env.tools` has the tools as normal functions by name, with the arguments and description of the mock ones.
- `env.now` is the date and time of the case. The agent has to read it from here, or its answers will depend on the day that the test runs.
- `forbidden` lists tools that the agent may never call, and `max_steps` is the most tool and model calls it should need in one run. Both are optional.
- `versions={"model": "..."}` is saved with every run, so that `compare` can show what is different between two reports.

If your agent does not keep the history itself, keep it in `start`:

```python
def start(env):
    history = []

    async def ask(message):
        history.append({"role": "user", "content": message})
        text = await my_agent(history, tools=env.tools)
        history.append({"role": "assistant", "content": text})
        return text

    return ask
```

## When a Reply Is More Than Text

Return a `Reply` if the agent waits for approval or has structured output:

```python
return Reply("Should I refund $40?", status="waiting_for_approval", data={"tool": "refund", "amount": 40})
```

If something has to be closed after a conversation, `start` can return an object with `send(message)` and `close()` instead of a function.

## Several Agents, Tokens and Cost

These are optional, and make the report more detailed.

- `env.tools_for("calendar_agent")` records the calls under the name of that agent. Use it instead of `env.tools` if several agents work together.
- `env.handoff("orchestrator", "calendar_agent")` records that one agent passed the work to another.
- `env.model_call("calendar_agent", "model-name", tokens_in=..., tokens_out=..., cost=...)` records a call to a model. Leave a number out if it is unknown, and never use 0 for it. `--max-cost` needs the cost.

If the provider of the model is down, raise `KitError`. The run is then an error, and does not count as a failure of the agent.

## Checks of Your Own

A rule that the case format does not cover can be a function. It gets the case and the run, and returns a `Result`. List it in `evals.py`:

```python
def reply_is_short(case, run):
    text = run.conversations[-1].turns[-1].output or ""
    return Result("pass") if len(text) < 500 else Result("fail", f"the reply has {len(text)} characters")

checks = [reply_is_short]
```

[`examples/support_agent/adapter.py`](../examples/support_agent/adapter.py) uses most of this in around 50 lines. It also keeps the connection in a file of its own, so that the agent never imports the kit.
