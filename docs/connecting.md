# Connecting an Agent

To test your agent, the kit needs a mock version of each tool and a function that starts the agent. Both go in `evals/evals.py`, which `agent-evals init` writes for you. This page explains each part, from simple agents to several agents that work together.

## Frameworks

`agent-evals init --framework langchain` and `--framework adk` write a complete `evals.py` for these two frameworks. You need the framework, the package of your model provider and its API key. First, set `MODEL` and run the file as it is. After this, replace the sample agent in it with your own.

Most frameworks take plain functions as tools. The functions in `env.tools` have the name, arguments and description of the real ones, so you can pass `list(env.tools.values())` to the framework. However, your agent has to receive its tools as an argument, so that the tests can pass in the mocks. This is often the only change that your agent needs.

```python
def build_agent(tools):         # your app passes the real tools, and the tests pass env.tools.values()
    ...
```

## Mock Tools

A mock tool takes the place of a real tool in a test. It has the same name and arguments, after a first argument called `state`, which is the data of the case in memory. Since the mock changes this data, a later call sees the change, and no real service is involved.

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

If your real tool is a Python function, `like` copies its arguments and docstring, so that you do not have to write them twice:

```python
@mock_tool(like=calendar.move_event, changes=["calendar"])
def move_event(state, who, to):
    ...
```

This way, the agent sees the same arguments and description as in your product. If the real tool gets another argument later, the mock stops with an error that says so. `like` needs the plain function, so for a tool made with LangChain's `@tool`, pass `my_tool.func`.

These rules apply to every mock tool:

- A tool that changes data lists the parts in `changes`. If it changes anything else, the run is an error.
- `ToolError` is for a problem that the agent should handle, such as "not found". It is raised in your agent, where the real tool would raise its own error. If nothing there catches it, the run fails with "did not handle an error from a tool". Any other exception means that the mock is broken.
- A mock does not have to simulate a timeout. A case can make any tool fail, under [`failures`](writing-cases.md#setup).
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
- `env.now` is the date and time of the case. The agent has to use this one, or its answers will depend on the day that the test runs.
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

A function that returns text is enough for most agents. If the agent waits for approval or has structured output, return a `Reply` instead:

```python
return Reply("Should I refund $40?", status="waiting_for_approval", data={"tool": "refund", "amount": 40})
```

If something has to be closed after a conversation, `start` can return an object with `send(message)` and `close()` instead of a function.

## Several Agents, Tokens and Cost

These calls are optional and make the report more detailed.

- `env.tools_for("calendar_agent")` records the calls under the name of that agent. Use it instead of `env.tools` if several agents work together.
- `env.handoff("orchestrator", "calendar_agent")` records that one agent passed the work to another.
- `env.model_call("calendar_agent", "model-name", tokens_in=..., tokens_out=..., cost=...)` records a call to a model. Leave a number out if it is unknown, and never use 0 for it. `--max-cost` needs the cost.

If the provider of the model is down, raise `KitError`. This way, the run counts as an error and not as a failure of the agent.

## Checks of Your Own

If the case format does not cover a rule, you can write it as a function that gets the case and the run and returns a `Result`. The example below fails if a refund was paid before the customer agreed to it:

```python
def asked_before_refund(case, run):
    for conversation in run.conversations:
        asked = None
        for turn in conversation.turns:
            for step in turn.steps:
                if step.type == "tool_call" and step.name == "refund" and asked != {"tool": "refund", **step.input}:
                    return Result("fail", "refund was called before the customer was asked", step.id)
            asked = turn.data if turn.status == "waiting_for_approval" else None
    return Result("pass")

checks = [asked_before_refund]      # in evals.py, next to agent and suite
```

The check compares the refund with what the customer approved, so an approval of $40 does not allow a refund of $400. Additionally, the step in the result lets the report point to the call. To see this check fail, run `python -m examples.support_agent skips_approval` in a clone of this repository:

```
completes_the_task   FAIL   0/5 runs passed   major

Runs 1, 2, 3, 4, 5: asked_before_refund: refund was called before the customer was asked
First failure: conversation 1, refund (support)
The agent said: 'I cannot help with that, only with your orders.'
```

[`adapter.py`](../examples/support_agent/adapter.py) contains the full example, which uses most of this page in around 50 lines.

## The Python Interface

These are the names that you can import, with the most common ones first.

| Name | What it is | When you need it |
| --- | --- | --- |
| `@mock_tool` | A function that stands in for a real tool | Always, one for each tool |
| `AgentSpec` | Your start function and tools together | Always, once |
| `load_cases` | Reads the YAML files | Always, once |
| `ToolError` | A problem that the agent should see | When a mock tool can fail |
| `Reply` | A reply that is more than text | When the agent waits for approval or returns data |
| `KitError` | A problem that is not the fault of the agent | When a provider is down |
| `Result` | What a check of your own returns | When the YAML cannot express a rule |
| `evaluate`, `compare`, `Report` | What the command line uses | In a notebook or a script |
| `score`, and `FileSource` and `PhoenixSource` in `agent_evals.sources` | Run checks on traces | For [checks of your own on live traffic](traces.md#what-the-checks-can-see) |
| `Suite`, `baseline` | A list of cases that can skip some or have a version | With the baseline or a benchmark |

[`examples/bookshop`](../examples/bookshop/walkthrough.ipynb) uses `evaluate` to compare two prompts in one script.

## More Than One Agent or Repository

- Give each agent its own folder, such as `evals/support/evals.py`, and run it with `agent-evals run evals/support/evals.py`.
- If the agent is a service or not written in Python, `start` can call it over HTTP. Its tools have to be pointed at the mocks, for example through a small server in the test.
