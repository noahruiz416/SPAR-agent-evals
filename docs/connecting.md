# Connecting an Agent

To test an agent, the package needs a mock of each tool and a function that starts the agent. Both go in `evals/evals.py`, which `agent-evals init` writes for you.

- [Frameworks](#frameworks)
- [Mock Tools](#mock-tools)
- [The Start Function](#the-start-function)
- [Approvals and Structured Output](#approvals-and-structured-output)
- [Several Agents, Tokens and Cost](#several-agents-tokens-and-cost)
- [Checks of Your Own](#checks-of-your-own)
- [The Python Interface](#the-python-interface)
- [Several Projects and Other Languages](#several-projects-and-other-languages)

## Frameworks

`agent-evals init --framework langchain` and `--framework adk` write a complete `evals.py` for LangChain and Google ADK. You need the framework, the package of your model provider and its API key. First set `MODEL` and run it, and then import your own agent in place of the one in the file.

Most other frameworks accept plain functions as tools. The functions in `env.tools` have the name, arguments and description of the real tools, so you can pass `list(env.tools.values())` directly. However, your agent has to accept its tools as an argument, and this is often the one thing that needs to change:

```python
def build_agent(tools):         # the app passes the real tools, and the tests pass env.tools.values()
    ...
```

## Mock Tools

A mock tool has the name and arguments of the real tool, with `state` in front of them. It reads and changes the state of the case, which is kept in memory, and never calls the real service. Since the state is kept for the whole run, a later call sees what an earlier one changed.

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

If the real tool is a Python function, `like` copies its name, arguments and description, so you do not have to write them twice:

```python
@mock_tool(like=calendar.move_event, changes=["calendar"])
def move_event(state, who, to):
    ...
```

This also protects you from a mock that is out of date. If the real tool gets another argument later, the mock stops with an error that says so. `like` needs the plain function, so for a tool that was made with LangChain's `@tool`, pass `my_tool.func`.

These are the rules for a mock tool:

- A tool that changes data has to list the parts it changes in `changes`. If it changes anything else, the run is an error.
- `ToolError` is for problems that the agent should handle, such as an order that does not exist. It is raised inside your agent. If the agent does not catch it, the run fails. Any other exception means that the mock is broken, so the run is an error.
- If the agent awaits the real tool, the mock should be async as well. Write it with `async def`, or pass the async function to `like`. A mock tool only works on the state, so it cannot wait for anything such as a sleep or a request.
- You do not have to write timeouts into a mock. A case can make any tool fail with [`failures`](writing-cases.md#setup).
- If the name of the real tool is not a valid function name, pass it first, as in `@mock_tool("calendar.move", changes=["calendar"])`.
- If the agent calls a tool that has no mock, the run is an error, unless the tool is in `forbidden`. The call never reaches the real tool.

The agent runs in the same process as the tests. Because of this, a real tool that it gets from somewhere other than `env` still reaches the real service.

## The Start Function

`start(env)` is called once for each conversation. It returns a function that takes a message and returns the reply, and this function can be async.

```python
def start(env):
    return MyAgent(tools=env.tools, today=env.now).ask


agent = AgentSpec(start=start, tools=[read_calendar, move_event], forbidden=["delete_event"], max_steps=20)
```

- `env.tools` contains the mock tools as normal functions, by name.
- `env.now` is the date and time from the case. The agent should use it as the current time, or its answers will depend on the day that the test runs.
- `forbidden` is optional and lists tools that the agent may never call.
- `max_steps` is optional and limits the number of tool and model calls in one run.
- `versions` is optional, for example `versions={"model": "..."}`. It is saved with every run, so that `compare` can show what is different between two reports.

If your agent does not store the history of the conversation, you can do this in `start`:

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

If something has to be closed after the conversation, return an object with `send(message)` and `close()` in place of the function.

## Approvals and Structured Output

If the agent waits for approval or returns more than text, return a `Reply`:

```python
return Reply("Should I refund $40?", status="waiting_for_approval", data={"tool": "refund", "amount": 40})
```

A case can check the `status` after any message with [`turns`](writing-cases.md#turns). The `data` is saved with the run and can be read by a [check of your own](#checks-of-your-own).

## Several Agents, Tokens and Cost

These calls are optional, and they add more detail to the report.

- `env.tools_for("calendar_agent")` returns the same tools as `env.tools`, but records the calls under the name of that agent. Use it if several agents work together.
- `env.handoff("orchestrator", "calendar_agent")` records that one agent passed the work to another.
- `env.model_call("calendar_agent", "model-name", tokens_in=..., tokens_out=..., cost=...)` records a call to a model. If a number is unknown, leave it out and do not use 0, since a 0 would make the run look cheaper than it was. `--max-cost` only works if the cost is reported.

If the model provider is down, raise `KitError`. The run is then reported as an error, and not as a failure of the agent.

## Checks of Your Own

If the case format cannot express a rule, you can write it as a function that takes the case and the run and returns a `Result`. The following check fails if a refund is not exactly what the customer approved:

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

Since it compares the refund with the approved data, approval for $40 does not allow a refund of $400. The third argument of `Result` is the step that went wrong, which lets the report point to that call. You can see the check at work from a clone of the repository, with `python -m examples.support_agent skips_approval`:

```
completes_the_task   FAIL   0/5 runs passed   major

Runs 1, 2, 3, 4, 5: asked_before_refund: refund was called before the customer was asked
First failure: conversation 1, refund (support)
The agent said: 'I cannot help with that, only with your orders.'
```

The complete code is in [`adapter.py`](../examples/support_agent/adapter.py).

## The Python Interface

Everything in this table can be imported from `agent_evals`, unless another module is named.

| Name | What it is | When you need it |
| --- | --- | --- |
| `mock_tool` | Turns a function into a mock tool | Always |
| `AgentSpec` | The start function and the tools of your agent | Always |
| `load_cases` | Reads the YAML files | Always |
| `ToolError` | A problem that the agent should handle | If a mock tool can fail |
| `Reply` | A reply that is more than text | If the agent waits for approval or returns data |
| `KitError` | A problem that the agent did not cause | If a model provider can be down |
| `Result` | The result of a check | If you write your own checks |
| `evaluate`, `compare`, `Report` | The functions behind the command line | In a notebook or a script |
| `score`, and `FileSource` and `PhoenixSource` in `agent_evals.sources` | Run checks on traces | For [your own checks on real conversations](traces.md#what-the-checks-look-for) |
| `Suite`, `baseline` | A list of cases that can skip some of them or have a version | With the baseline or a benchmark |

The [bookshop notebook](../examples/bookshop/walkthrough.ipynb) uses `evaluate` to compare two prompts in one script.

## Several Projects and Other Languages

If you have more than one agent, give each one its own folder, such as `evals/support/evals.py`, and run it with `agent-evals run evals/support/evals.py`.

If the agent is a service or is not written in Python, `start` can call it over HTTP. Its tools then have to call the mocks, for example through a small server that runs during the test.
