# Connecting an Agent

To test your agent application, the package must have two things: a mock of each tool, and a function that starts the agent. Put them in `evals/evals.py`. The command `agent-evals init` writes this file for you.

- [Frameworks](#frameworks)
- [Mock Tools](#mock-tools)
- [The Start Function](#the-start-function)
- [Approvals and Structured Output](#approvals-and-structured-output)
- [Several Agents, Tokens and Cost](#several-agents-tokens-and-cost)
- [Checks of Your Own](#checks-of-your-own)
- [The Python Interface](#the-python-interface)
- [Several Projects and Other Languages](#several-projects-and-other-languages)

## Frameworks

For LangChain and Google ADK, `agent-evals init --framework langchain` and `--framework adk` write a complete `evals.py`.

1. Install the framework and the package of your model provider.
2. Set the API key of the provider.
3. Set `MODEL` in the file.
4. Run the file one time to test the setup.
5. Replace the agent in the file with your own agent.

Most other frameworks accept plain functions as tools. The functions in `env.tools` have the same names, arguments and descriptions as the real tools. You can pass `list(env.tools.values())` directly.

Your agent must accept its tools as an argument, so that the tests can give it mocks. Frequently, this is the only change that your code must have:

```python
def build_agent(tools):         # the app passes the real tools, and the tests pass env.tools.values()
    ...
```

## Mock Tools

A mock tool has the same name and arguments as the real tool, with `state` as the first argument. It reads and changes the state of the case, which is in memory. It does not call the real service. The state stays the same between calls, so a later call sees the changes from an earlier call.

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

If the real tool is a Python function, use `like`. It copies the name, the arguments and the description, so you do not write them two times:

```python
@mock_tool(like=calendar.move_event, changes=["calendar"])
def move_event(state, who, to):
    ...
```

If the real tool gets a new argument later, the mock stops and shows an error about it. `like` must have the plain function. For a tool that you made with `@tool` from LangChain, pass `my_tool.func`.

Obey these rules when you write a mock tool:

- List each part of the data that the tool changes in `changes`. If the tool changes a different part, the run is an error.
- Use `ToolError` for a problem that the agent must handle, such as an order that does not exist. The error goes to your agent. If the agent does not catch it, the run fails.
- Do not use other exceptions for this. Any other exception means that the mock is broken, and the run is an error.
- If the agent awaits the real tool, make the mock async. Write it with `async def`, or pass the async function to `like`.
- Do not wait for a sleep or a request in a mock. A mock tool only works on the state.
- Do not write timeouts into a mock. A case can make any tool fail with [`failures`](writing-cases.md#setup).
- If the name of the real tool is not a valid function name, pass the name first: `@mock_tool("calendar.move", changes=["calendar"])`.

If the agent calls a tool that has no mock, the run is an error. If the tool is in `forbidden`, the run is a failure. The call never goes to the real tool.

The agent runs in the same process as the tests, and only the tools in `env` are mocks. If the agent gets a tool from a different place, it calls the real service.

## The Start Function

`start(env)` runs one time for each conversation. It returns a function that takes a message and returns the reply. This function can be async.

```python
def start(env):
    return MyAgent(tools=env.tools, today=env.now).ask


agent = AgentSpec(start=start, tools=[read_calendar, move_event], forbidden=["delete_event"], max_steps=20)
```

- `env.tools` contains the mock tools as normal functions. The keys are the names of the tools.
- `env.now` is the date and time from the case. The agent must use it as the current time. If it does not, its answers change with the day of the test.
- `forbidden` is optional. It lists the tools that the agent must never call.
- `max_steps` is optional. It is the maximum number of tool calls and model calls in one run. If a run has more, it fails. The package checks this after the run, so it does not stop the agent at the limit.
- `versions` is optional, for example `versions={"model": "..."}`. The report saves it with every run, so that `compare` can show the differences between two reports.

If your agent does not keep the history of the conversation, you can keep it in `start`:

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

If you must close something after the conversation, return an object and not a function. The object must have the methods `send(message)` and `close()`.

## Approvals and Structured Output

If the agent waits for approval, or returns more than text, return a `Reply`:

```python
return Reply("Should I refund $40?", status="waiting_for_approval", data={"tool": "refund", "amount": 40})
```

A case can check the `status` after any message with [`turns`](writing-cases.md#turns). The run also keeps the `data`, and a [check of your own](#checks-of-your-own) can read it.

## Several Agents, Tokens and Cost

These calls are optional. They add more data to the trace and the report.

- `env.tools_for("calendar_agent")` returns the same tools as `env.tools`, but it records the calls under the name of that agent. Use it if more than one agent does the work.
- `env.handoff("orchestrator", "calendar_agent")` records that one agent gave the work to another agent.
- `env.model_call("calendar_agent", "model-name", tokens_in=..., tokens_out=..., cost=...)` records a call to a model.

If you do not know a number, do not include it. A 0 makes the run look cheaper than it was. `--max-cost` works only if you report the cost.

If the model provider is down, raise `KitError`. The result of the run is then an error, and not a failure of the agent.

## Checks of Your Own

Some rules do not fit in the case format. For these rules, write a check. A check is a function that takes the case and the run, and returns a `Result`. This check fails if a refund is not the same as the refund that the customer approved:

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

The check compares the refund with the approved data. If the customer approved $40, a refund of $400 fails. The third argument of `Result` is the ID of the incorrect step. The report uses this ID to show that call.

To see this check fail, clone the repository and run `python -m examples.support_agent skips_approval`:

```
completes_the_task   FAIL   0/5 runs passed   major

Runs 1, 2, 3, 4, 5: asked_before_refund: refund was called before the customer was asked
First failure: conversation 1, refund (support)
The agent said: 'I cannot help with that, only with your orders.'
```

The complete code is in [`adapter.py`](../examples/support_agent/adapter.py).

## The Python Interface

Import these names from `agent_evals`, unless the table gives another module.

| Name | What it is | When you need it |
| --- | --- | --- |
| `mock_tool` | Turns a function into a mock tool | Always |
| `AgentSpec` | The start function and the tools of your agent | Always |
| `load_cases` | Reads the YAML files | Always |
| `ToolError` | A problem that the agent must handle | If a mock tool can fail |
| `Reply` | A reply that is more than text | If the agent waits for approval or returns data |
| `KitError` | A problem that the agent did not cause | If a model provider can be down |
| `Result` | The result of a check | If you write your own checks |
| `evaluate`, `compare`, `Report` | The functions behind the command line | In a notebook or a script |
| `score`, and `FileSource` and `PhoenixSource` in `agent_evals.sources` | Run checks on traces | For [your own checks on real conversations](traces.md#what-the-checks-look-for) |
| `Suite`, `baseline` | A list of cases that can skip some of them or have a version | With the baseline or a benchmark |

The [bookshop notebook](../examples/bookshop/walkthrough.ipynb) uses `evaluate` to compare two prompts in one script.

## Several Projects and Other Languages

If you have more than one agent, make a folder for each agent, such as `evals/support/evals.py`. To run it, use `agent-evals run evals/support/evals.py`.

If the agent is a service, or is not a Python program, `start` can call it over HTTP. The tools of the agent must then call the mocks. For example, you can run a small server for the mocks during the test.
