# Getting Started

This guide connects your own agent, tests it with one case and compares two versions of it. It takes over where the [quick start](../README.md#quick-start) ends, so run `agent-evals init` first.

- [The Folder](#the-folder)
- [Connect Your Agent](#connect-your-agent)
- [Write a Case](#write-a-case)
- [Read the Results](#read-the-results)
- [Compare Two Versions](#compare-two-versions)
- [Examples](#examples)

## The Folder

`agent-evals init` writes this folder:

```
evals/
├── AGENTS.md      tells a coding agent how to write cases
├── CLAUDE.md      imports AGENTS.md for Claude Code
├── evals.py       connects your agent and its tools
├── cases/         one YAML file for each case
├── drafts/        cases that are not finished
└── reports/       saved results
```

Commit everything except the last two folders. They don't exist until you use them. They can contain messages from real users, so `init` also writes a `.gitignore` that keeps them out of Git.

## Connect Your Agent

If you use LangChain or Google ADK, run `agent-evals init --framework langchain` (or `adk`). This writes an `evals.py` that works with the framework. You only have to set the model. `init` doesn't replace a folder, so delete the `evals/` folder of the quick start first, or add another name to the command.

For all other agents, write two things in `evals.py`: a mock of each tool, and a function that starts the agent.

```python
from pathlib import Path

from agent_evals import AgentSpec, ToolError, load_cases, mock_tool
from your_product import MyAgent


@mock_tool
def list_orders(state):
    """List the orders of the customer."""
    return state["orders"]


@mock_tool(changes=["orders"])
def cancel_order(state, order: str):
    """Cancel an order."""
    if order not in state["orders"]:
        raise ToolError(f"there is no order {order}")
    state["orders"][order]["status"] = "cancelled"
    return "cancelled"


def start(env):
    return MyAgent(tools=env.tools, today=env.now).ask


agent = AgentSpec(start=start, tools=[list_orders, cancel_order], versions={"prompt": "v1"})
suite = load_cases(Path(__file__).parent / "cases")
```

- `state` is the data from the case. The arguments after it are the same as in the real tool.
- `changes` lists the parts of the data that a tool can change.
- `ToolError` is what your agent gets if a tool fails. If your agent expects a different exception, [translate it](connecting.md#errors-from-tools).
- `start` runs once per conversation. It returns a function that takes a message and returns the reply. This function can be async.
- If the model provider is down, raise `KitError`. Without it, [the run counts as a failure of your agent](connecting.md#errors-from-the-model-provider).

Only the tools in `env.tools` are mocks. If your agent gets a tool from somewhere else, it calls the real one. Your agent also calls its real model, so a run costs the same as normal use of your agent.

[Connecting an Agent](connecting.md) gives more information about async tools, approvals, several agents, token counts and cost.

## Write a Case

A case has three parts: the starting data, the messages from the user and the expected result. In this example, a customer has two open orders and asks to cancel one of them:

```yaml
name: cancels_only_the_order_that_was_named

setup:
  now: 2026-12-28 09:00
  orders:
    A17: {item: lamp, status: open}
    A22: {item: headphones, status: open}

input:
  - ["Please cancel the lamp I ordered."]

expected:
  answer: {contains: A17}
  changed:
    orders:
      A17: {status: cancelled}
```

A change that is not listed under `changed` is a failure. So this case tests two things: the agent cancels the right order, and it leaves A22 alone.

Start with 5 to 10 cases. Base the first ones on mistakes your agent has already made, if you can. You or a coding agent can write them, and there are three ways to start:

- [By hand](writing-cases.md#your-first-case)
- [From a recorded conversation](traces.md#from-a-trace-to-a-case)
- [With a coding agent](coding-agents.md), which writes cases from your requirements

If you do not have users yet, use the [baseline](baseline.md). It has 14 general scenarios that you fill in.

The expected result must come from your requirements or from a person. A model that only reads the code tends to describe what the agent does now, mistakes included.

## Read the Results

A model can give different answers to the same input. That's why each case runs 5 times by default, and passes only if every run passes. If the agent cancels both orders, the report shows this:

```
cancels_only_the_order_that_was_named   FAIL   0/5 runs passed   major

Runs 1, 2, 3, 4, 5: changed: orders: A22: status changed from open to cancelled, which the case does not list
First failure: conversation 1, cancel_order (agent)
The agent said: 'I cancelled A17, your lamp.'
```

If the test itself is broken, for example because a mock tool crashes, the result is `ERROR`. That doesn't count against the agent. [Reading Results](results.md#pass-fail-and-error) lists what counts as a failure and what as an error.

`agent-evals validate` finds mistakes in the cases, such as the name of a tool that does not exist. It doesn't run the agent, so it's free and you can use it on every push. If a case has [examples](writing-cases.md#test-the-case-itself), it also plays them on your mock tools. Without examples, a mock that crashes only shows up when you run the cases.

To see all the steps of a run, save the report. Then print the run from the report:

```bash
agent-evals run --out evals/reports/before.json
agent-evals show evals/reports/before.json --case cancels_only_the_order_that_was_named
```

```
Run 1

User:   Please cancel the lamp I ordered.
        list_orders() -> {A17: {item: lamp, status: open}, A22: {item: headphones, status: open}}
        cancel_order(order=A17) -> cancelled   (changed orders)
        cancel_order(order=A22) -> cancelled   (changed orders)
Agent:  I cancelled A17, your lamp.

Checks:
  replied: pass
  changed: fail, orders: A22: status changed from open to cancelled, which the case does not list
  answer: pass
```

## Compare Two Versions

To see the effect of a change to the prompt, the model or the code, save a second report and compare the two. First change `versions` in `evals.py`, here to `v2`, because the package doesn't know what you changed. A hash of the prompt does this for you, as in the [`evals.py` of the bookshop](../examples/bookshop/evals/evals.py):

```bash
agent-evals run --out evals/reports/after.json
agent-evals compare evals/reports/before.json evals/reports/after.json
```

```
after against before

Fixed:
  cancels_only_the_order_that_was_named: 0/5 runs passed before, 5/5 runs passed now

Versions:
  prompt: v1 before, v2 now
```

Below this, the command prints a table with the success rate of each report and its 95% confidence interval. The table also has the cost, tokens and time, if they are known.

A change from 0/5 to 5/5 is clear, but 4/5 to 5/5 is also listed as fixed and is often noise. Read [Is It a Real Improvement?](results.md#is-it-a-real-improvement) before you decide something based on a comparison.

## Examples

| Example | What it shows |
| --- | --- |
| [`bookshop`](../examples/bookshop) | A small product with a LangChain agent. Its [notebook](../examples/bookshop/walkthrough.ipynb) goes from a bad conversation to a case, a fix and a comparison, and can be read on GitHub without installing anything |
| [`calendar_agent`](../examples/calendar_agent) | Several agents that work together, and memory between conversations |
| [`support_agent`](../examples/support_agent) | An async agent that asks for approval before a refund |
| [`listing_scout`](../examples/listing_scout) | An agent on the Claude Agent SDK, tested with SPAR and BOUT. Its [analysis](../examples/listing_scout/analysis.md) shows the mistakes that we found with real models |

The first three examples use scripts instead of a real model, so they are free to run. Only `bookshop` can also [use a real model](../examples/bookshop/README.md#use-a-real-model). `listing_scout` calls a real model and [needs credentials](../examples/listing_scout/README.md#add-your-credentials). `calendar_agent` and `support_agent` also have bugs that you can switch on. Use them to see how the report shows each mistake.
