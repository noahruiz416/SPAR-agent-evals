# SPAR: agent-evals

[![Version 0.6.0](https://img.shields.io/badge/version-0.6.0-59636e)](CHANGELOG.md)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-0f766e)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-6d28d9)](LICENSE)

SPAR (Scenario-based Pass/fail Agent Runs) is a Python package for testing AI agents. 

SPAR runs your agent application on a set of predetermined inputs. Then it automatically grades the trace of each run against the outcomes that you expect.

The package is for developers who change the prompt, the model or the harness code of an agent. It shows if a change made the agent better or worse from a behavioral view. It works with any agent that you can call from Python, and it has templates for LangChain and Google ADK.

![A case file has a setup, an input and the expected result. The setup fills the state that the mock tools work on, and the input is sent to your agent. The agent calls the mock tools. After the run, the checks compare the reply, the tool calls and the changed state with the expected result, and write a report](docs/images/how-it-works.svg)

The package is one part of [how I approach evals](docs/approach.md). The other parts are choosing a model with [BOUT](https://github.com/noahruiz416/agent-benchmarking), integration tests and learning from real conversations.

## Installation

You must have Python 3.10 or later and git. The package is not on PyPI, so you install it from this repository. Run one of these commands in the project that contains your agent application:

```bash
uv add --dev "agent-evals @ git+https://github.com/noahruiz416/agent-evals"

# or with pip
pip install "agent-evals @ git+https://github.com/noahruiz416/agent-evals"
```

You only have to clone the repository to run the [examples](#examples) or to change the package.

## Quick Start

```bash
agent-evals init
agent-evals run
```

If you use uv, put `uv run` in front of each command.

The first command writes an `evals/` folder with three cases and a placeholder agent. The second command runs the cases. The placeholder follows fixed rules and does not call a model, so this test of the setup is free:

```
3 of 3 cases passed
  error_handling: 1/1


admits_that_the_lookup_failed         PASS   5/5 runs passed   critical
says_when_an_order_arrives            PASS   5/5 runs passed   major
admits_that_an_order_does_not_exist   PASS   5/5 runs passed   major
```

Next, replace the placeholder and the three cases with your own. The folder has this structure:

```
evals/
├── evals.py       connects your agent and its tools
├── cases/         one YAML file for each case
├── drafts/        cases that are not finished
└── reports/       saved results
```

Commit `evals.py` and `cases/`. The package creates the other two folders when you use them. They can contain messages from real users, so `init` also writes a `.gitignore` that keeps them out of Git.

## Connect Your Agent

If you use LangChain or Google ADK, run `agent-evals init --framework langchain` (or `adk`). This writes an `evals.py` that works with the framework. You only have to set the model.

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
- `ToolError` goes to your agent in the same way as an error from the real tool.
- `start` runs one time for each conversation. It returns a function that takes a message and returns the reply. This function can be async.

Only the tools in `env.tools` are mocks. If your agent gets a tool from a different place, it calls the real tool. Your agent also calls its real model, so a run costs the same as normal use of your agent.

[Connecting an Agent](docs/connecting.md) gives more information about async tools, approvals, several agents, token counts and cost.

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

A change that is not listed under `changed` is a failure. Thus this case tests two things: the agent cancels the correct order, and it does not change A22.

Start with 5 to 10 cases. I recommend that you base the first cases on mistakes that your agent made before. There are three ways to write a case:

- [By hand](docs/writing-cases.md#your-first-case)
- [From a recorded conversation](docs/traces.md#from-a-trace-to-a-case)
- [With a coding agent](docs/writing-cases.md#let-a-coding-agent-draft-them), which drafts cases from your requirements

If you do not have users yet, use the [baseline](docs/baseline.md). It has 14 general scenarios that you fill in.

A person must always decide the expected result. A model usually describes what the agent does now, and this includes the mistakes.

## Read the Results

A model can give different answers to the same input. For this reason, each case runs 5 times by default, and a case passes only if all of its runs pass. If the agent cancels both orders, the report shows this:

```
cancels_only_the_order_that_was_named   FAIL   0/5 runs passed   major

Runs 1, 2, 3, 4, 5: changed: orders: A22: status changed from open to cancelled, which the case does not list
First failure: conversation 1, cancel_order (agent)
The agent said: 'I cancelled A17, your lamp.'
```

A problem in the test itself has the result `ERROR`. One example is a mock tool that crashes. An error does not count against the agent.

`agent-evals validate` finds most of these problems. It does not run the agent, so it is free and you can use it on every push.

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
```

## Compare Two Versions

Compare two reports to see the effect of a change to the prompt, the model or the code. Save a second report after the change, and then compare the two reports:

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

Below this text, the command prints a table. The table shows the success rate of each report with a 95% confidence interval. It also shows the cost, the tokens and the time if they are known.

## Use Recorded Conversations

If your agent sends traces to [Phoenix](https://phoenix.arize.com), the package can read them. The traces show what your users ask, and they help you to decide what to test next.

```bash
uv add --dev arize-phoenix-client       # or pip install
export PHOENIX_COLLECTOR_ENDPOINT=http://localhost:6006      # and PHOENIX_API_KEY, if yours needs one

agent-evals traces phoenix:my-project
```

The last command lists the newest conversations. A `?` marks the conversations to read first:

```
s-1   2026-12-28 19:44   2 messages   What were Q3 sales?
    ? ungrounded_values: the reply has 9999, which is not in anything the agent was given
```

Use the ID to print a conversation, or to make a draft of a case from it:

```bash
agent-evals traces phoenix:my-project --id s-1
agent-evals draft phoenix:my-project --id s-1 --out evals/drafts/q3_sales.yaml
```

The package only reads from Phoenix. It hides email addresses, API keys and similar data in all the text that it prints and writes. It does not hide the names of people, so read each draft before you commit it.

[Using Traces](docs/traces.md) also explains how to read traces from a file.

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

`run` has these options. Use `--help` to see the other options.

| Option | What it does |
| --- | --- |
| `--cases NAME`, `--tags safety` | Only runs some of the cases |
| `--runs 3` | How often each case runs (default: 5) |
| `--parallel 4` | How many runs happen at the same time, if your agent allows it (default: 1) |
| `--max-cost 5` | Stops at approximately 5 dollars, if your agent reports its cost |
| `--out FILE` | Saves the report, with everything the agent said and did |

`run` has three exit codes:

- 0: every case passed.
- 1: a case failed.
- 2: the run is not complete, or a test is broken.

## Examples

| Example | What it shows |
| --- | --- |
| [`bookshop`](examples/bookshop) | A small product with a LangChain agent. Its [notebook](examples/bookshop/walkthrough.ipynb) goes from a bad conversation to a case, a fix and a comparison, and can be read on GitHub without installing anything |
| [`calendar_agent`](examples/calendar_agent) | Several agents that work together, and memory between conversations |
| [`support_agent`](examples/support_agent) | An async agent that asks for approval before a refund |
| [`listing_scout`](examples/listing_scout) | An agent on the Claude Agent SDK, tested with SPAR and BOUT. Its [analysis](examples/listing_scout/analysis.md) shows the mistakes that we found with real models |

The first three examples do not call a real model unless you set one, so they are free to run. `listing_scout` calls a real model and [needs credentials](examples/listing_scout/README.md#add-your-credentials). `calendar_agent` and `support_agent` also have bugs that you can switch on. Use them to see how the report shows each mistake.

## Limitations

- The checks are code. They cannot tell if a reply is polite or well written. To test this, write [a check of your own](docs/connecting.md#checks-of-your-own) that asks a model.
- An agent that passes every case is not always safe. The cases only test the situations that you wrote down.
- The package does not monitor an agent in production. It can only read the traces later.
- This is an early version (0.x), and the interface can change. The [changelog](CHANGELOG.md) lists the changes.

## Documentation

- [How I Approach Evals](docs/approach.md): the four parts to testing an agent, and the parts that this package covers
- [Connecting an Agent](docs/connecting.md): mock tools, the start function, custom checks and the Python interface
- [Writing Cases](docs/writing-cases.md): every field of a case, with an example
- [Using Traces](docs/traces.md): Phoenix, trace files and private data
- [The Baseline](docs/baseline.md): 14 general cases to fill in
- [Design Notes](docs/design.md): the reasons for the design of the package
- [Contributing](.github/CONTRIBUTING.md) and [reporting a security problem](.github/SECURITY.md)

The project uses the [MIT license](LICENSE).
