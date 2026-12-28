# agent-evals

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-0f766e)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-6d28d9)](LICENSE)
[![Changelog](https://img.shields.io/badge/changelog-0.5.0-59636e)](CHANGELOG.md)

**Test what your AI agent does, with your own tools and data.**

You describe a situation in a short YAML file: what the user says, what the tools know and what should be true afterwards. The kit runs your real agent in that situation several times, with mock tools in place of the real ones, and code checks the result.

```
cancels_only_the_order_that_was_named   FAIL   0/5 runs passed   major

Runs 1, 2, 3, 4, 5: changed: orders: A22: status changed from open to cancelled, which the case does not list
First failure: conversation 1, cancel_order (agent)
The agent said: 'I cancelled A17, your lamp.'
```

The reply looks fine. The agent also cancelled another order, and the report shows which call did it.

## Install It, Do Not Clone It

agent-evals is a development dependency, like pytest. Run this in the project that has your agent:

```bash
uv add --dev "agent-evals @ git+https://github.com/noahruiz416/agent-evals"

# without uv
pip install "agent-evals @ git+https://github.com/noahruiz416/agent-evals"
```

You need Python 3.10 or later and git. The tests are your own, and live next to your code in a folder called `evals/`:

```
your-repo/
├── pyproject.toml          lists agent-evals as a development dependency
├── your_product/           your agent. It does not import agent-evals
└── evals/                  written by `agent-evals init`, then yours to change
    ├── evals.py            connects your agent and its tools          commit
    ├── cases/              one YAML file per case                     commit
    └── drafts/ reports/    can hold what real users said              ignored by Git
```

You only need a clone to run the [examples](#examples) or to work on the kit itself.

## Quick Start

```bash
agent-evals init        # writes evals/
agent-evals run         # runs the cases in it
```

With uv, put `uv run` in front. This works right away and is free, because `init` starts you off with a small rule-based agent in place of yours. The output ends with:

```
says_when_an_order_arrives   PASS   5/5 runs passed   major
```

Next, replace that agent with your own, and the three cases in `evals/cases/` with cases for it. The ones from `init` only fit the placeholder.

## 1. Connect Your Agent

For LangChain or Google ADK, start from a file that is already connected, and set your model in it:

```bash
agent-evals init --framework langchain       # or adk
```

For anything else, `evals/evals.py` needs a mock of each tool and a function that starts your agent:

```python
from pathlib import Path

from agent_evals import AgentSpec, ToolError, load_cases, mock_tool
from your_product import MyAgent

@mock_tool
def list_orders(state):                     # `state` is the data of the case
    """List the orders of the customer."""
    return state["orders"]

@mock_tool(changes=["orders"])              # the data that this tool may change
def cancel_order(state, order: str):        # the arguments after `state` are those of the real tool
    """Cancel an order."""
    if order not in state["orders"]:
        raise ToolError(f"there is no order {order}")       # raised in your agent, like an error of the real tool
    state["orders"][order]["status"] = "cancelled"
    return "cancelled"

def start(env):                             # called once per conversation
    return MyAgent(tools=env.tools, today=env.now).ask      # a function from a message to the reply

agent = AgentSpec(start=start, tools=[list_orders, cancel_order], versions={"prompt": "v1"})
suite = load_cases(Path(__file__).parent / "cases")
```

Your agent keeps its real model and prompt, so each run costs what it normally costs. The tools in `env.tools` are mocks. If your agent also gets a real tool in another way, that one is still called for real.

[Connecting an agent](docs/connecting.md) covers async agents, approvals, several agents and cost.

## 2. Write a Case

This is the case from the top of the page:

```yaml
name: cancels_only_the_order_that_was_named

setup:                                      # what the tools know when the run starts
  now: 2026-12-28 09:00
  orders:
    A17: {item: lamp, status: open}
    A22: {item: headphones, status: open}

input:                                      # conversations, each a list of messages
  - ["Please cancel the lamp I ordered."]

expected:                                   # what has to be true afterwards
  answer: {contains: A17}
  changed:                                  # anything else that changes is a failure
    orders:
      A17: {status: cancelled}
```

There are three ways to get one:

| You have | Do this |
| --- | --- |
| Something the agent should do | [Write the file by hand](docs/writing-cases.md#your-first-case) |
| A conversation that went wrong | [Turn the trace into a case](#4-learn-from-real-conversations) |
| A list of requests, or nothing yet | [Let a coding agent draft cases](docs/writing-cases.md#let-a-coding-agent-draft-them) from your requirements |

In all three, a person decides what is expected. A model that fills it in tends to describe what your agent does today, mistakes included.

Start with five to ten cases from real failures. If you have no users yet, the [baseline](docs/baseline.md) has 14 general scenarios to pick from.

## 3. Run and Compare

```bash
agent-evals validate                                 # finds mistakes in the cases. Free, so it can run on every push
agent-evals run --runs 1                             # a quick look while you work
agent-evals run --out evals/reports/before.json      # 5 runs per case, because a model does not always do the same
```

A case passes if all of its runs did. `4/5` means that the agent can do it, but not every time. Change the prompt, the model or the code, run again and compare:

```bash
agent-evals run --out evals/reports/after.json
agent-evals compare evals/reports/before.json evals/reports/after.json
```

```
Fixed:
  cancels_only_the_order_that_was_named: 0/5 runs passed before, 5/5 runs passed now

Versions:
  prompt: v1 before, v2 now
```

`Versions` comes from the `AgentSpec`. Below this is a table with the success rate and time, and with tokens and cost if your agent reports them.

A run ends as `ERROR` if the test itself broke, for example because a mock tool crashed. That does not count against the agent.

## 4. Learn From Real Conversations

Traces show you problems that you did not think to test. If your agent sends them to [Phoenix](https://phoenix.arize.com), name the project:

```bash
uv add --dev arize-phoenix-client       # or pip install
export PHOENIX_COLLECTOR_ENDPOINT=http://localhost:6006      # and PHOENIX_API_KEY, if yours needs one

agent-evals traces phoenix:my-project
```

This lists the newest conversations and marks the ones to read first:

```
s-1   2026-12-28 19:44   2 messages   What were Q3 sales?
    ? ungrounded_values: the reply has 9999, which is not in anything the agent was given
```

Turn one into a draft, say what should have happened, and move it to `evals/cases/`:

```bash
agent-evals draft phoenix:my-project --id s-1 --out evals/drafts/q3_sales.yaml
```

The kit only reads from Phoenix. It hides emails, keys and similar data, but not the names of people. For other tools, export the traces to a file and use its path in place of `phoenix:my-project`. [Using traces](docs/traces.md) has the format.

## Examples

The [walkthrough notebook](examples/bookshop/walkthrough.ipynb) shows one round of work in a small product with a LangChain agent: a bad chat becomes a case, the prompt is fixed, and `compare` shows that it helped. You can read it on GitHub with its output.

| Example | What it shows |
| --- | --- |
| [`bookshop`](examples/bookshop) | A whole project with its `evals/` folder, laid out as above |
| [`calendar_agent`](examples/calendar_agent) | Memory, several agents and the baseline. It has bugs you can switch on |
| [`support_agent`](examples/support_agent) | Approval before a refund, with a check of its own |

All three are free to run, because scripts stand in for the models.

## Reference

| Command | What it does |
| --- | --- |
| `agent-evals init` | Writes the `evals/` folder |
| `agent-evals validate` | Finds mistakes in cases, without running the agent |
| `agent-evals run` | Runs the cases |
| `agent-evals compare A B` | Shows what broke and what got fixed between saved reports |
| `agent-evals traces SOURCE` | Lists recorded conversations, and what to read first |
| `agent-evals draft SOURCE --id ID` | Turns one of them into a draft of a case |
| `agent-evals prompt` | Prints a prompt for a coding agent that drafts cases |

The options of `run` that you will need most:

- `--cases NAME` or `--tags safety` runs a part of the cases.
- `--runs 3` sets how often each case runs. The default is 5.
- `--parallel 4` does four runs at the same time, if your agent allows it.
- `--max-cost 5` stops after around 5 dollars. Your agent has to [report its cost](docs/connecting.md#several-agents-tokens-and-cost).
- `--out FILE` saves everything the agent said and did, so keep it out of Git.

`run` exits with 0 if everything passed, 1 if a case failed, and 2 if it is incomplete or a test is broken.

| Guide | What it covers |
| --- | --- |
| [Connecting an agent](docs/connecting.md) | Mock tools, the start function, your own checks, and the Python interface |
| [Writing cases](docs/writing-cases.md) | One case from start to finish, every field, and the terms |
| [Using traces](docs/traces.md) | Phoenix, other tools and private data |
| [The baseline](docs/baseline.md) | 14 optional cases for behavior that most agents need |

## What It Does Not Do

- It does not watch your agent live. `traces` looks at recorded conversations when you run it.
- It has no LLM judge, so it cannot grade tone or style. A [check of your own](docs/connecting.md#checks-of-your-own) can call one.
- It does not prove that an agent is safe. It shows how the agent did in the situations you described.

To compare agents or models on general work that somebody else wrote, use [agent-benchmarking](https://github.com/noahruiz416/agent-benchmarking), which is built on this kit.

## Contributing

See the [contributor guide](.github/CONTRIBUTING.md), and [the security policy](.github/SECURITY.md) for private reports. The license is [MIT](LICENSE).
