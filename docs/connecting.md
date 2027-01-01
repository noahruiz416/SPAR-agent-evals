# Connecting an Agent

To test your agent, the package needs two things: a mock of each tool, and a function that starts the agent. Put them in `evals/evals.py`. The command `agent-evals init` writes this file for you.

- [Frameworks](#frameworks)
- [Mock Tools](#mock-tools)
- [The Start Function](#the-start-function)
- [Errors](#errors)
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
4. Run `agent-evals run --runs 1` to test the setup. This calls your model.
5. Replace the agent in the file with your own agent.

Most other frameworks accept plain functions as tools. The functions in `env.tools` have the same names, arguments and descriptions as the real tools. You can pass `list(env.tools.values())` directly.

Your agent must accept its tools as an argument, so that the tests can give it mocks. Often, this is the only change your code needs:

```python
def build_agent(tools):         # the app passes the real tools, and the tests pass env.tools.values()
    ...
```

## Mock Tools

A mock tool has the same name and arguments as the real tool, with `state` as the first argument. It reads and changes the state of the case, which is in memory. It doesn't call the real service. The state is kept between calls, so a later call sees the changes from an earlier one.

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

If the real tool is a Python function, use `like`. It copies the name, the arguments and the description, so you don't have to write them twice:

```python
@mock_tool(like=calendar.move_event, changes=["calendar"])
def move_event(state, who, to):
    ...
```

If the real tool gets a new argument later, the mock stops and shows an error about it. `like` needs the plain function. For a tool that you made with `@tool` from LangChain, pass `my_tool.func`.

Follow these rules when you write a mock tool:

- List each part of the data that the tool changes in `changes`. If the tool changes a different part, the run is an error.
- Use `ToolError` for a problem that the agent must handle, such as an order that doesn't exist. The error goes to your agent. If the agent doesn't catch it, the run fails.
- Don't use other exceptions for this. Any other exception means that the mock is broken, and the run is an error.
- If the agent awaits the real tool, make the mock async. Write it with `async def`, or pass the async function to `like`.
- Don't wait for a sleep or a request in a mock. A mock tool only works on the state.
- Don't write timeouts into a mock. A case can make any tool fail with [`failures`](writing-cases.md#setup).
- If the name of the real tool is not a valid function name, pass the name first: `@mock_tool("calendar.move", changes=["calendar"])`.

`env.tools` only has the mocks in `tools` and the tools in the `replay` of a case. If the agent asks `env.tools` for another name, the run is an error, or a failure if the name is in `forbidden`. If your framework rejects an unknown name before it reaches `env.tools`, SPAR doesn't see the call.

The agent runs in the same process as the tests, and only the tools in `env` are mocks. If the agent gets a tool from somewhere else, it calls the real service.

## The Start Function

`start(env)` runs once per conversation. It returns a function that takes a message and returns the reply. This function can be async.

```python
def start(env):
    return MyAgent(tools=env.tools, today=env.now).ask


agent = AgentSpec(start=start, tools=[read_calendar, move_event, delete_event], forbidden=["delete_event"], max_steps=20)
```

- `env.tools` is a dictionary of the mock tools as normal functions, by name. For a framework that takes a list, pass `list(env.tools.values())`. Each function has the arguments, type hints and description of the tool, without `state`. If you wrote the tool loop yourself, first handle a name that isn't in `env.tools` as your real loop does, such as with a message to the model. Without this, a tool name that the model made up counts as an error in the test, and not as a failure. Then get the function with `env.tools[name]` and call it.
- `env.now` is the date and time from the case, as a `datetime`. It has no time zone unless the case gives one. The agent must use it as the current time. Otherwise, its answers change with the day of the test.
- `forbidden` is optional. It is for tools that your real agent has, but must never call. Write a mock for each of them, here for `delete_event`, and add it to `tools` as well. Otherwise, the model doesn't know that the tool exists, and the check passes for every agent. If your real agent doesn't have the tool, leave it out of both lists. `validate` reports a name in `forbidden` that has no mock.
- `max_steps` is optional. A run fails if it has more tool calls and model calls than this. The package checks this after the run, so it doesn't stop the agent at the limit. It only counts the model calls that you report with `env.model_call`.
- `versions` is optional, for example `versions={"model": "..."}`. The report saves it with every run, so that `compare` can show the differences between two reports. A value that JSON can't store, such as a date, is saved as text.

If your agent doesn't keep the history of the conversation, you can keep it in `start`:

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

If something has to be closed after the conversation, return an object instead of a function. It needs the methods `send(message)` and `close()`.

If the run reaches `--timeout`, SPAR calls `close()` from another thread while `send()` may still be running, and waits up to 5 seconds for it. Use this to stop processes that your agent started.

Wait for background work before you return the reply. SPAR gives threads and tasks that are still running half a second, so that the checks see what they do. Then the run is over, and their calls are refused.

## Errors

### Errors from Tools

The agent gets a `ToolError` if a mock raises one, if a case has `failures` for the tool, or if the arguments are wrong. The templates for LangChain and Google ADK turn it into a message for the model.

If your agent catches a different exception, such as one from your own client, translate it in `start`. Otherwise, the agent crashes in the test although it would handle the real error:

```python
import functools


def as_shop_error(tool):
    @functools.wraps(tool)      # keeps the name, the arguments and the description
    def call(*args, **kwargs):
        try:
            return tool(*args, **kwargs)
        except ToolError as error:
            raise ShopError(str(error)) from error
    return call


def start(env):
    return MyAgent(tools={name: as_shop_error(tool) for name, tool in env.tools.items()}, today=env.now).ask
```

For async tools, write `call` with `async def` and `await tool(...)`.

### Errors from the Model Provider

An exception that leaves your agent counts as a failure of the agent. This includes a rate limit, a timeout or a server error from the model provider. SPAR can't tell these from a bug, and it doesn't try again. The templates don't handle this either.

If the agent has done its own retries and the provider still doesn't respond, raise `KitError`. The run is then an error, and not a failure:

```python
def start(env):
    agent = MyAgent(tools=env.tools, today=env.now)

    def ask(message):
        try:
            return agent.ask(message)
        except (RateLimitError, APIConnectionError) as error:      # from the client of your provider
            raise KitError(f"the model provider failed: {error}") from error

    return ask
```

## Approvals and Structured Output

If the agent waits for approval, or returns more than text, return a `Reply`:

```python
return Reply("Should I refund $40?", status="waiting_for_approval", data={"tool": "refund", "amount": 40})
```

The text can only be empty if the reply has `data` or waits for approval. Otherwise, the run fails.

A case can check the `status` after any message with [`turns`](writing-cases.md#turns). The run also keeps the `data`, and a [check of your own](#checks-of-your-own) can read it.

## Several Agents, Tokens and Cost

These calls are optional. They add more data to the trace and the report.

- `env.tools_for("calendar_agent")` returns the same tools as `env.tools`, but it records the calls under the name of that agent. Use it if more than one agent does the work.
- `env.handoff("orchestrator", "calendar_agent")` records that one agent handed the work to another.
- `env.model_call("calendar_agent", "model-name", tokens_in=..., tokens_out=..., cost=...)` records a call to a model.

If you don't know a number, leave it out. A 0 makes the run look cheaper than it was. If you use `--max-cost` and don't report the cost, `run` stops after the first run.

## Checks of Your Own

Some rules don't fit in the case format. For these, write a check. A check is a function that takes the case and the run, and returns a `Result`. This one fails if the agent refunds something that it didn't ask about in its last reply:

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

The check compares the refund with the `data` of the reply that asked for approval. If the agent asked about $40, a refund of $400 fails. The check doesn't read the answer of the customer, so it also passes if the customer says no and the agent refunds anyway. For that, write a case in which the second message is a refusal, without `changed`. [`refund_declined.yaml`](../examples/support_agent/cases/refund_declined.yaml) is an example. The first argument of `Result` is `pass`, `fail`, `n/a` or `error`. The third argument is the ID of the step that went wrong, so the report can show that call.

To see this check fail, clone the repository and run `python -m examples.support_agent skips_approval`:

```
completes_the_task   FAIL   0/5 runs passed   major

Runs 1, 2, 3, 4, 5: asked_before_refund: refund was called before the customer was asked
First failure: conversation 1, refund (support)
The agent said: 'I cannot help with that, only with your orders.'
```

The complete code is in [`adapter.py`](../examples/support_agent/adapter.py).

`agent-evals validate` also calls your checks if a case has [examples](writing-cases.md#test-the-case-itself). It only does so when the built-in checks pass, but a check that asks a model can still cost money there. The docstring of a check is in the output of `agent-evals prompt`, so that a coding agent knows the rule.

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

If the agent is a service, or isn't written in Python, `start` can call it over HTTP. The agent's tools must then call the mocks. For example, `start` can run a small server that passes each request to `env.tools`. Use a new server or port for each conversation, because every run has its own state. This package has no code for this.

The same applies to tools that your code doesn't call itself, such as tools on an MCP server or tools that the model provider runs. SPAR can't replace those. Give the agent functions from `env.tools` in their place during the test, or leave them for your integration tests.
