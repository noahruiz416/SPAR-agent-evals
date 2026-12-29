# agent-evals

agent-evals is a Python test kit for AI agents. It runs your real agent with mock versions of its tools and checks what the agent did, as well as what it said. It is for developers who want to know if a change to a prompt, a model or a tool made their agent better or worse.

You describe a situation in a YAML file, called a case: the data that the tools start with, what the user says and what should be true afterwards. The kit runs each case several times, because a model does not always do the same thing twice. After this, a report shows which cases passed and what went wrong in the others. It works with any agent that can be called from Python, and there are templates for LangChain and Google ADK.

The example below shows why the data is checked and not only the reply. A user asks the agent to cancel a lamp. The agent answers that it cancelled the lamp, but it also cancelled a second order.

![The case sets up two open orders and asks the agent to cancel the lamp. The agent, with its real model and prompt, calls cancel_order for both. The data that is left is compared with what the case expected, and the headphones should not have been cancelled](docs/images/one-run.svg)

The report for this case shows the change that was not expected:

```
cancels_only_the_order_that_was_named   FAIL   0/5 runs passed   major

Runs 1, 2, 3, 4, 5: changed: orders: A22: status changed from open to cancelled, which the case does not list
First failure: conversation 1, cancel_order (agent)
The agent said: 'I cancelled A17, your lamp.'
```

## Installation

You need Python 3.10 or later and git. Add the kit as a development dependency of the project that contains your agent, in the same way as pytest:

```bash
uv add --dev "agent-evals @ git+https://github.com/noahruiz416/agent-evals"

# without uv
pip install "agent-evals @ git+https://github.com/noahruiz416/agent-evals"
```

You only need to clone this repository to run its [examples](#examples) or to change the kit.

## Getting Started

First, create the `evals/` folder and run the cases in it. If you use uv, put `uv run` in front of each command.

```bash
agent-evals init
agent-evals run
```

This is free, since `init` writes a small rule-based agent as a placeholder. The report ends with one line for each case, such as:

```
says_when_an_order_arrives   PASS   5/5 runs passed   major
```

After this works, replace the placeholder with your own agent and the three sample cases with your own cases. This is what your repository looks like:

```
your-repo/
├── pyproject.toml          lists agent-evals as a development dependency
├── your_product/           your agent, which does not import agent-evals
└── evals/
    ├── evals.py            connects your agent and its tools
    ├── cases/              one YAML file for each case
    └── drafts/ reports/    can contain what real users said, so Git ignores them
```

## Connecting Your Agent

For LangChain or Google ADK, `agent-evals init --framework langchain` (or `adk`) writes a complete file, and you only need to set your model in it.

For any other agent, edit `evals/evals.py`. It needs a mock of each tool and a function that starts your agent:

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

The agent keeps its real model, so a run costs what your agent normally costs. Further, only the tools in `env.tools` are mocks. If your agent gets a real tool in another way, that tool is called for real.

[Connecting an agent](docs/connecting.md) covers async agents, approvals, several agents and cost.

## Writing a Case

This is the case from the example above:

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

The headphones are not listed under `expected`, so they have to stay as they were. Any change that a case does not list is a failure.

I recommend starting with five to ten cases, based on things that have already gone wrong. There are several ways to write them:

- [Write a case by hand](docs/writing-cases.md#your-first-case)
- [Turn a trace into a case](docs/traces.md#from-a-trace-to-a-case), if your agent already has users
- [Let a coding agent draft them](docs/writing-cases.md#let-a-coding-agent-draft-them) from your requirements
- [Use the baseline](docs/baseline.md), a set of 14 general scenarios for agents that have no users yet

In each of these, a person should decide what is expected. If a model fills this in, it tends to describe what your agent does now, including its mistakes.

## Comparing Two Versions

Save a report, change the prompt, the model or the code, and save another one. Then compare the two:

```bash
agent-evals run --out evals/reports/before.json
agent-evals run --out evals/reports/after.json
agent-evals compare evals/reports/before.json evals/reports/after.json
```

```
Fixed:
  cancels_only_the_order_that_was_named: 0/5 runs passed before, 5/5 runs passed now

Versions:
  prompt: v1 before, v2 now
```

By default each case runs five times, and it passes if all five runs do. A result of `4/5` means that the agent can do the task but is not reliable.

If the test itself breaks, for example because a mock tool crashed, the run is an `ERROR` and does not count as a failure of the agent. `agent-evals validate` finds most mistakes in cases without running the agent. Since this is free, you can run it on every push.

## Finding Cases in Real Conversations

The traces of your agent show what users really do, so they are a good source of cases. If your agent sends its traces to [Phoenix](https://phoenix.arize.com), you can list the newest conversations:

```bash
uv add --dev arize-phoenix-client       # or pip install
export PHOENIX_COLLECTOR_ENDPOINT=http://localhost:6006      # and PHOENIX_API_KEY, if yours needs one

agent-evals traces phoenix:my-project
```

A line with `?` marks a conversation that is worth reading first:

```
s-1   2026-12-28 19:44   2 messages   What were Q3 sales?
    ? ungrounded_values: the reply has 9999, which is not in anything the agent was given
```

Next, turn this conversation into a draft, fill in what should have happened and move it to `evals/cases/`:

```bash
agent-evals draft phoenix:my-project --id s-1 --out evals/drafts/q3_sales.yaml
```

The kit only reads from Phoenix. It hides emails, keys and similar data in what it writes. However, it does not hide the names of people, so read a draft before you commit it. Traces from other tools can be read [from a file](docs/traces.md#other-tools).

## Command Line

| Command | Purpose |
| --- | --- |
| `agent-evals init` | Write the `evals/` folder |
| `agent-evals validate` | Find mistakes in the cases without running the agent |
| `agent-evals run` | Run the cases |
| `agent-evals compare A B` | Show what broke and what was fixed between saved reports |
| `agent-evals traces SOURCE` | List recorded conversations and mark the ones to read first |
| `agent-evals draft SOURCE --id ID` | Turn a conversation into a draft of a case |
| `agent-evals prompt` | Print a prompt for a coding agent that drafts cases |

These are the most common options of `run`:

| Option | Purpose |
| --- | --- |
| `--cases NAME`, `--tags safety` | Only run some of the cases |
| `--runs 3` | How often each case runs. The default is 5 |
| `--parallel 4` | Runs at the same time, if your agent allows it |
| `--max-cost 5` | Stop after around 5 dollars, if your agent reports its cost |
| `--out FILE` | Save everything the agent said and did. Keep this file out of Git |

`run` exits with 0 if every case passed, 1 if a case failed, and 2 if the run is incomplete or a test is broken.

## Examples

All examples are free to run, since scripts take the place of the models.

- [`examples/bookshop`](examples/bookshop) is a small product with a LangChain agent and its own `evals/` folder. Its [notebook](examples/bookshop/walkthrough.ipynb) turns a bad conversation into a case, fixes the prompt and checks that the fix worked. You can read it on GitHub with its output.
- [`examples/calendar_agent`](examples/calendar_agent) covers memory and several agents, with bugs that can be switched on.
- [`examples/support_agent`](examples/support_agent) covers approval before a refund, also with bugs that can be switched on.

## Limitations

- The checks are code, so they cannot judge if a reply is kind or well written. For this, [a check of your own](docs/connecting.md#checks-of-your-own) can ask a model.
- The kit does not monitor your agent live.
- A suite that passes does not show that an agent is safe. It only covers the situations that you wrote down.
- Comparing models or agents on general tasks is out of scope for this project. [agent-benchmarking](https://github.com/noahruiz416/agent-benchmarking) does this and is built on this kit.

## Documentation

- [Connecting an agent](docs/connecting.md): mock tools, the start function and checks of your own
- [Writing cases](docs/writing-cases.md): a first case, every field and the terms used in reports
- [Using traces](docs/traces.md): Phoenix, other tools and private data
- [The baseline](docs/baseline.md): 14 general scenarios
- [Design notes](docs/design.md): the decisions behind the kit
- [Changelog](CHANGELOG.md), [contributor guide](.github/CONTRIBUTING.md) and [security policy](.github/SECURITY.md)

This project is available under the [MIT license](LICENSE).
