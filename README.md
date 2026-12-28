# agent-evals

A customer writes: *"Please cancel the lamp I ordered."* Your agent answers: *"I cancelled A17, your lamp."* It did. It also cancelled their headphones, and nothing in the reply says so.

agent-evals is a test kit for that kind of mistake. It runs your real agent in a situation you describe, with mock tools in place of the real ones, and looks at what the agent did as well as what it said.

![The case sets up two open orders and asks the agent to cancel the lamp. The agent, with its real model and prompt, calls cancel_order for both. The data that is left is compared with what the case expected, and the headphones should not have been cancelled](docs/images/one-run.svg)

In your terminal, the same thing looks like this:

```
cancels_only_the_order_that_was_named   FAIL   0/5 runs passed   major

Runs 1, 2, 3, 4, 5: changed: orders: A22: status changed from open to cancelled, which the case does not list
First failure: conversation 1, cancel_order (agent)
The agent said: 'I cancelled A17, your lamp.'
```

## Install it, don't clone it

Treat it like pytest: a development dependency of the project your agent lives in. You need Python 3.10 or later, and git.

```bash
uv add --dev "agent-evals @ git+https://github.com/noahruiz416/agent-evals"

# without uv
pip install "agent-evals @ git+https://github.com/noahruiz416/agent-evals"
```

The tests are yours. They sit next to your code, in a folder that `agent-evals init` writes and you then change:

```
your-repo/
├── pyproject.toml          lists agent-evals as a development dependency
├── your_product/           your agent. It does not import agent-evals
└── evals/
    ├── evals.py            connects your agent and its tools          commit
    ├── cases/              one YAML file per case                     commit
    └── drafts/ reports/    can hold what real users said              ignored by Git
```

The only reasons to clone this repository are to run its [examples](#see-it-in-a-whole-project) or to change the kit.

## Try it before you connect anything

```bash
agent-evals init
agent-evals run
```

(With uv, that is `uv run agent-evals init`.) This costs nothing, because `init` puts a small rule-based agent where yours will go. The last lines are:

```
says_when_an_order_arrives   PASS   5/5 runs passed   major
```

When you have seen it work, replace that agent with yours and the three cases with your own. They only fit the placeholder.

## Connect your agent

On LangChain or Google ADK, `agent-evals init --framework langchain` (or `adk`) writes a file that is already connected. Set your model in it and you are done.

Anything else takes one file, `evals/evals.py`. It needs a mock of each tool, and a function that starts your agent:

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

Two things to know. Your agent keeps its real model, so **a run costs what your agent normally costs**. And only the tools in `env.tools` are mocks: if your agent gets a real tool some other way, that tool is called for real.

Async agents, approvals, several agents and cost are in [Connecting an agent](docs/connecting.md).

## Write a case

Here is the lamp again, as a file:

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

You never mention the headphones under `expected`. Whatever you leave out has to stay as it was.

Five to ten cases are a good start, and the best ones come from things that already went wrong. You can [write them by hand](docs/writing-cases.md#your-first-case), [make them from traces](#find-out-what-to-test-next), or [have a coding agent draft them](docs/writing-cases.md#let-a-coding-agent-draft-them) from your requirements. No users yet? The [baseline](docs/baseline.md) has 14 general scenarios to pick from.

However a case starts, a person should decide what is expected. A model that fills it in tends to describe what your agent does today, mistakes included.

## Did the change help?

Save a report, change the prompt, the model or the code, and save another one:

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

Each case runs five times, because a model does not always do the same thing twice. All five have to pass. `4/5` means that the agent can do it, but not every time.

If the test itself breaks, say because a mock tool crashed, the run ends as `ERROR` and does not count against the agent. `agent-evals validate` finds most mistakes in cases before that. It is free, so you can run it on every push.

## Find out what to test next

You will not think of everything your users do, but your traces have it. If your agent sends them to [Phoenix](https://phoenix.arize.com):

```bash
uv add --dev arize-phoenix-client       # or pip install
export PHOENIX_COLLECTOR_ENDPOINT=http://localhost:6006      # and PHOENIX_API_KEY, if yours needs one

agent-evals traces phoenix:my-project
```

You get the newest conversations, with a `?` under the ones to read first:

```
s-1   2026-12-28 19:44   2 messages   What were Q3 sales?
    ? ungrounded_values: the reply has 9999, which is not in anything the agent was given
```

Turn that one into a draft, fill in what should have happened, and move it to `evals/cases/`:

```bash
agent-evals draft phoenix:my-project --id s-1 --out evals/drafts/q3_sales.yaml
```

The kit only reads from Phoenix. It hides emails, keys and similar data in what it writes, **but not the names of people**, so read a draft before you commit it. Traces from other tools work too, as [a file](docs/traces.md).

## See it in a whole project

[`examples/bookshop`](examples/bookshop) is a small product with a LangChain agent and an `evals/` folder laid out as above. Its [notebook](examples/bookshop/walkthrough.ipynb) goes once around the loop: a bad chat becomes a case, the prompt is fixed, and `compare` shows that it helped. GitHub shows it with its output, so there is nothing to install.

Two smaller ones have bugs that you can switch on: [`calendar_agent`](examples/calendar_agent) for memory and several agents, and [`support_agent`](examples/support_agent) for approval before a refund. All three are free to run, because scripts stand in for the models.

## Command line

```
agent-evals init                  write the evals/ folder
agent-evals validate              find mistakes in the cases, without running the agent
agent-evals run                   run the cases
    --cases NAME, --tags safety       only some of them
    --runs 3                          how often each case runs (5)
    --parallel 4                      runs at the same time, if your agent allows it
    --max-cost 5                      stop after around 5 dollars, if your agent reports its cost
    --out FILE                        save everything the agent said and did. Keep it out of Git
agent-evals compare A B           what broke and what got fixed between saved reports
agent-evals traces SOURCE         recorded conversations, and what to read first
agent-evals draft SOURCE --id ID  turn one of them into a draft of a case
agent-evals prompt                a prompt for a coding agent that drafts cases
```

`run` exits with 0 if everything passed, 1 if a case failed, and 2 if it is incomplete or a test is broken.

## Limits

The checks are code, so they cannot tell you if a reply is kind or well written. [A check of your own](docs/connecting.md#checks-of-your-own) can ask a model. The kit does not watch your agent live, and a suite that passes does not make an agent safe: it tells you about the situations you wrote down, and no others.

If you want to compare models or agents on general work that somebody else wrote, you want [agent-benchmarking](https://github.com/noahruiz416/agent-benchmarking), which is built on this kit.

---

[Every field of a case](docs/writing-cases.md) · [Changelog](CHANGELOG.md) · [Why it works this way](docs/design.md) · [Contributing](.github/CONTRIBUTING.md) · [Report a security problem](.github/SECURITY.md) · [MIT license](LICENSE)
