# agent-evals

agent-evals is a Python package for testing AI agents. It runs your agent against mock versions of its tools, and then checks the reply, the tool calls and the data that changed.

It is for developers who want to know if a change to the prompt, the model or the code made their agent better or worse. It works with any agent that can be called from Python, and it has templates for LangChain and Google ADK. The checks are written in code and not done by another model, so the package does not need an API key of its own.

![A case file has a setup, an input and the expected result. The setup fills the state that the mock tools work on, and the input is sent to your agent. The agent calls the mock tools. After the run, the checks compare the reply, the tool calls and the changed state with the expected result, and write a report](docs/images/how-it-works.svg)

## Installation

You need Python 3.10 or later and git. The package is not on PyPI, so it is installed from this repository as a development dependency of the project that your agent is in:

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

If you use uv, put `uv run` in front of each command. The first command writes an `evals/` folder with three cases and a small placeholder agent, which follows fixed rules and does not call a model. Because of this, the first run is free:

```
3 of 3 cases passed
  error_handling: 1/1


admits_that_the_lookup_failed         PASS   5/5 runs passed   critical
says_when_an_order_arrives            PASS   5/5 runs passed   major
admits_that_an_order_does_not_exist   PASS   5/5 runs passed   major
```

After this, replace the placeholder with your own agent and the three cases with your own. The folder looks like this:

```
evals/
├── evals.py       connects your agent and its tools
├── cases/         one YAML file for each case
├── drafts/        cases that are not finished
└── reports/       saved results
```

Commit `evals.py` and `cases/`. The other two are created when you need them. They can contain what real users said, so the `.gitignore` that `init` writes keeps them out of Git.

## Connect Your Agent

If your agent uses LangChain or Google ADK, `agent-evals init --framework langchain` (or `adk`) writes an `evals.py` that already works with it. You only need to set the model.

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
- `ToolError` is raised inside your agent, in the same way as an error from the real tool.
- `start` is called once for each conversation. It returns a function that takes a message and returns the reply, and this function can be async.

There are two things to know before you run it. First, your agent still uses its real model, so a run costs what your agent normally costs. Second, only the tools in `env.tools` are mocks. If your agent gets a real tool in some other way, that tool is called for real.

[Connecting an Agent](docs/connecting.md) covers async tools, approvals, several agents, token counts and cost.

## Write a Case

A case has the starting data, the messages from the user and the expected result. This one has a customer with two open orders who asks to cancel one of them:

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

Any change that is not listed under `changed` is a failure. Because of this, the case also fails if the agent cancels A22, even though the case does not mention it under `expected`.

Around five to ten cases are enough to start with. I recommend that you take the first ones from mistakes that your agent already made, since these are the ones you want to notice if they come back. There are three ways to write them:

- [By hand](docs/writing-cases.md#your-first-case)
- [From a recorded conversation](docs/traces.md#from-a-trace-to-a-case)
- [With a coding agent](docs/writing-cases.md#let-a-coding-agent-draft-them), which drafts them from your requirements

If you do not have any users yet, the [baseline](docs/baseline.md) has 14 general scenarios that you can fill in. In every case, a person should decide what the expected result is. A model that writes it tends to describe what the agent does now, including its mistakes.

## Read the Results

Each case runs 5 times by default, because a model can give a different answer to the same input. A case only passes if all of its runs pass. If the agent cancels both orders, the report shows this:

```
cancels_only_the_order_that_was_named   FAIL   0/5 runs passed   major

Runs 1, 2, 3, 4, 5: changed: orders: A22: status changed from open to cancelled, which the case does not list
First failure: conversation 1, cancel_order (agent)
The agent said: 'I cancelled A17, your lamp.'
```

A problem in the test itself, such as a mock tool that crashes, is reported as `ERROR` and does not count against the agent. `agent-evals validate` finds most of these problems without running the agent, so it is free and can run on every push.

To see everything that happened in a run, save the report and print the run from it:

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

After you change the prompt, the model or the code, save a second report and compare the two:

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

Below this, a table has the success rate of each report with a 95% confidence interval, and the cost, tokens and time if they are known.

## Use Recorded Conversations

If your agent sends traces to [Phoenix](https://phoenix.arize.com), the package can read them. This shows what your users actually ask, which helps to decide what to test next.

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

From here, you can print a conversation and turn it into the draft of a case:

```bash
agent-evals traces phoenix:my-project --id s-1
agent-evals draft phoenix:my-project --id s-1 --out evals/drafts/q3_sales.yaml
```

The package only reads from Phoenix. Email addresses, API keys and similar data are hidden in what it prints and writes. However, names of people are not, so read a draft before you commit it. [Using Traces](docs/traces.md) also explains how to read traces from a file.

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

These are the options of `run` that you will need most often. `--help` lists all of them.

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

All three are free to run, since a script takes the place of the model. The last two also have bugs that you can switch on to see how they are reported.

## Limitations

- The checks are written in code, so they cannot tell if a reply is polite or well written. If you need this, [a check of your own](docs/connecting.md#checks-of-your-own) can ask a model.
- A suite that passes does not show that an agent is safe. It only covers the situations that you wrote down.
- The package does not monitor an agent in production. It can only read the traces afterwards.
- This is an early version (0.x), so the interface can still change. The [changelog](CHANGELOG.md) lists what is different.

To compare models or agents on general tasks that are already written, see [agent-benchmarking](https://github.com/noahruiz416/agent-benchmarking), which is built on this package.

## Documentation

- [Connecting an Agent](docs/connecting.md): mock tools, the start function, custom checks and the Python interface
- [Writing Cases](docs/writing-cases.md): every field of a case, with a worked example
- [Using Traces](docs/traces.md): Phoenix, trace files and private data
- [The Baseline](docs/baseline.md): 14 general cases to fill in
- [Design Notes](docs/design.md): why the package works the way it does
- [Contributing](.github/CONTRIBUTING.md) and [reporting a security problem](.github/SECURITY.md)

The project uses the [MIT license](LICENSE).
