# agent-evals

[![Version 0.6.0](https://img.shields.io/badge/version-0.6.0-59636e)](CHANGELOG.md)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-0f766e)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-6d28d9)](LICENSE)

agent-evals is a Python package for testing AI agents. It runs your agent application on a set of predetermined inputs and then automatically grades the trace of each run against the outcomes that you expect. The tools that your agent depends on can be replaced with mocks, so that every run starts from the same data.

It is for developers who want to know if a change to the prompt, the model or the code made their agent better or worse. It works with any agent that can be called from Python, and it has templates for LangChain and Google ADK.

![A case file has a setup, an input and the expected result. The setup fills the state that the mock tools work on, and the input is sent to your agent. The agent calls the mock tools. After the run, the checks compare the reply, the tool calls and the changed state with the expected result, and write a report](docs/images/how-it-works.svg)

## How I Approach Evals

There are four parts to testing an agent.

First, you have to choose a model or an agent. For this I built [agent-benchmarking](https://github.com/noahruiz416/agent-benchmarking) on top of this package. It runs them on the same general tasks and compares success, cost and tokens.

After this, agent-evals tests if your agent conducts the correct behaviors. Its tools and data are mocked, so the tests can run each time the prompt, the model or the code changes, in this way we isolate away external dependencies purposefully and test how changes to prompts/model type impact agent behavior.

However, a mock cannot show that the real tool works. This needs integration tests, which are not part of this package. They run the agent with its real tools in a test environment, for example with a database that is reset before each run. External APIs can still be mocked, or you can use the test mode of the provider if there is one. Since these tests are slower, they are better suited to a few checks before a release.

Finally, once your agent has users, agent-evals can read their recorded conversations. A mistake in one of them can be turned into a case, so that you notice if it comes back.

Both projects grade the outcome instead of the exact steps, since there is usually more than one good way to finish a task. I believe that evals should use as many cheap and deterministic evaluators as possible, so the grading is done with code. Because of this, grading is free and the same trace always gets the same grade. A model should only be used as a judge for what code cannot check, such as the tone of a reply.

## Installation

You need Python 3.10 or later and git. Since the package is not on PyPI, you have to install it from this repository, inside the project that contains your agent application:

```bash
uv add --dev "agent-evals @ git+https://github.com/noahruiz416/agent-evals"

# or with pip
pip install "agent-evals @ git+https://github.com/noahruiz416/agent-evals"
```

You only need to clone the repository to run the [examples](#examples) or to work on the package itself.

## Quick Start

```bash
agent-evals init
agent-evals run
```

If you use uv, put `uv run` in front of each command. The first command writes an `evals/` folder with three cases and a placeholder agent, and the second one runs them. The placeholder follows a fixed set of rules instead of calling a model, so that you can test the setup for free:

```
3 of 3 cases passed
  error_handling: 1/1


admits_that_the_lookup_failed         PASS   5/5 runs passed   critical
says_when_an_order_arrives            PASS   5/5 runs passed   major
admits_that_an_order_does_not_exist   PASS   5/5 runs passed   major
```

From here, replace the placeholder and the three cases with your own. The folder looks like this:

```
evals/
├── evals.py       connects your agent and its tools
├── cases/         one YAML file for each case
├── drafts/        cases that are not finished
└── reports/       saved results
```

Commit `evals.py` and `cases/`. The other two folders are created when you need them, and they can contain messages from real users. Because of this, the `.gitignore` that `init` writes keeps them out of Git.

## Connect Your Agent

If your agent uses LangChain or Google ADK, `agent-evals init --framework langchain` (or `adk`) writes an `evals.py` that already works with the framework, so you only need to set the model.

For any other agent, `evals.py` needs a mock of each tool and a function that starts the agent:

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
- `changes` lists the parts of the data that a tool is allowed to change.
- `ToolError` is raised inside your agent, as an error from the real tool would be.
- `start` is called once for each conversation. It returns a function that takes a message and returns the reply, and this function can be async.

Only the tools in `env.tools` are mocked. Your agent application still calls its real model, so a run costs the same as normal usage of your agent. Additionally, if your agent gets a tool from somewhere other than `env.tools`, the real tool is called.

[Connecting an Agent](docs/connecting.md) covers async tools, approvals, several agents, token counts and cost.

## Write a Case

Each case is made up of the starting data, a set of predetermined messages from the user and the expected result. In the example below, a customer has two open orders and asks to cancel one of them:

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

Any change that is not listed under `changed` counts as a failure. In this way we test that the agent cancels the correct order, and also that it leaves A22 alone.

Around 5 to 10 cases are enough to start with, and I recommend that you base the first ones on mistakes that your agent has already made. There are three ways to write them:

- [By hand](docs/writing-cases.md#your-first-case)
- [From a recorded conversation](docs/traces.md#from-a-trace-to-a-case)
- [With a coding agent](docs/writing-cases.md#let-a-coding-agent-draft-them), which drafts them from your requirements

If you do not have any users yet, the [baseline](docs/baseline.md) has 14 general scenarios that you can fill in. However, a person should always decide on the expected result, since a model tends to describe the current behavior of the agent, including its mistakes.

## Read the Results

A model can give a different answer to the same input, so each case runs 5 times by default and only passes if all of its runs pass. If the agent cancels both orders, the report shows the following:

```
cancels_only_the_order_that_was_named   FAIL   0/5 runs passed   major

Runs 1, 2, 3, 4, 5: changed: orders: A22: status changed from open to cancelled, which the case does not list
First failure: conversation 1, cancel_order (agent)
The agent said: 'I cancelled A17, your lamp.'
```

A problem in the test itself, such as a mock tool that crashes, is reported as `ERROR` and does not count against the agent. In this way we separate the mistakes of the agent from the mistakes in the test. Most of these problems can also be found with `agent-evals validate`, which is free and can run on every push, since it does not run the agent.

To see the full trace of a run, save the report and then print the run from it:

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
```

## Compare Two Versions

To test how a change to the prompt, the model or the code impacts your agent, save a second report after the change and then compare the two:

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

Below this, the command prints a table with the success rate of each report and its 95% confidence interval, along with the cost, tokens and time if they are known.

## Use Recorded Conversations

If your agent sends traces to [Phoenix](https://phoenix.arize.com), the package can read them, so that you can see what your users ask and decide which behaviors to test next.

```bash
uv add --dev arize-phoenix-client       # or pip install
export PHOENIX_COLLECTOR_ENDPOINT=http://localhost:6006      # and PHOENIX_API_KEY, if yours needs one

agent-evals traces phoenix:my-project
```

This lists the newest conversations and marks the ones that are worth reading first with a `?`:

```
s-1   2026-12-28 19:44   2 messages   What were Q3 sales?
    ? ungrounded_values: the reply has 9999, which is not in anything the agent was given
```

Use the ID to print a conversation, or to turn it into the draft of a case:

```bash
agent-evals traces phoenix:my-project --id s-1
agent-evals draft phoenix:my-project --id s-1 --out evals/drafts/q3_sales.yaml
```

The package only reads from Phoenix, and it hides email addresses, API keys and similar data in everything that it prints and writes. However, it does not hide the names of people, so read each draft before you commit it. [Using Traces](docs/traces.md) also explains how to read traces from a file.

## Commands

| Command | What it does |
| --- | --- |
| `agent-evals init` | Writes the `evals/` folder |
| `agent-evals validate` | Finds mistakes in the cases, without running the agent |
| `agent-evals run` | Runs the cases |
| `agent-evals show REPORT` | Prints a saved report, or one run of it with `--case` |
| `agent-evals compare A B` | Shows what broke and what was fixed between saved reports |
| `agent-evals traces SOURCE` | Lists recorded conversations, or prints one with `--id` |
| `agent-evals draft SOURCE --id ID` | Turns a recorded conversation into the draft of a case |
| `agent-evals prompt` | Prints a prompt for a coding agent that drafts cases |

`run` has these options, and `--help` lists the rest:

| Option | What it does |
| --- | --- |
| `--cases NAME`, `--tags safety` | Only runs some of the cases |
| `--runs 3` | How often each case runs (default: 5) |
| `--parallel 4` | How many runs happen at the same time, if your agent allows it (default: 1) |
| `--max-cost 5` | Stops after around 5 dollars, if your agent reports its cost |
| `--out FILE` | Saves the report, with everything the agent said and did |

`run` exits with 0 if every case passed, 1 if a case failed, and 2 if the run is incomplete or a test is broken.

## Examples

| Example | What it shows |
| --- | --- |
| [`bookshop`](examples/bookshop) | A small product with a LangChain agent. Its [notebook](examples/bookshop/walkthrough.ipynb) goes from a bad conversation to a case, a fix and a comparison, and can be read on GitHub without installing anything |
| [`calendar_agent`](examples/calendar_agent) | Several agents that work together, and memory between conversations |
| [`support_agent`](examples/support_agent) | An async agent that asks for approval before a refund |

None of the examples call a real model unless you set one, so they are free to run. The last two also have bugs that you can switch on, so that you can see how each mistake is reported.

## Limitations

- The checks are written in code, so they cannot tell if a reply is polite or well written. If you need to test this, [a check of your own](docs/connecting.md#checks-of-your-own) can ask a model.
- Passing every case does not show that an agent is safe, since the cases only cover the situations that you wrote down.
- The package does not monitor an agent in production, and can only read its traces afterwards.
- This is an early version (0.x), so the interface can still change. The [changelog](CHANGELOG.md) lists what is different.

## Documentation

- [Connecting an Agent](docs/connecting.md): mock tools, the start function, custom checks and the Python interface
- [Writing Cases](docs/writing-cases.md): every field of a case, with a worked example
- [Using Traces](docs/traces.md): Phoenix, trace files and private data
- [The Baseline](docs/baseline.md): 14 general cases to fill in
- [Design Notes](docs/design.md): why the package works the way it does
- [Contributing](.github/CONTRIBUTING.md) and [reporting a security problem](.github/SECURITY.md)

The project uses the [MIT license](LICENSE).
