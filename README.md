# SPAR: agent-evals

[![Version 0.6.0](https://img.shields.io/badge/version-0.6.0-59636e)](CHANGELOG.md)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-0f766e)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-6d28d9)](LICENSE)

SPAR (Scenario-based Pass/fail Agent Runs) is a Python kit for testing the behavior of AI agents.

SPAR runs your agent application on a set of predetermined inputs, written by a person or an AI agent. Then it automatically grades the trace of each run against the outcomes that you expect.

The kit is for developers who build AI agent applications and want to know how changes to the system prompt, model choice or app code affect agent performance. It measures this with metrics such as success rate, cost and time.

It works with any agent that you can call from Python, and it has templates for LangChain and Google ADK.

![A case file has a setup, an input and the expected result. The setup fills the state that the mock tools work on, and the input is sent to your agent. The agent calls the mock tools. After the run, the checks compare the reply, the tool calls and the changed state with the expected result, and write a report](docs/images/how-it-works.svg)

## Behaviors

Each case tests one behavior of your agent. Tag the case with that behavior, and the report counts the results for each tag.

| Behavior | What it means |
| --- | --- |
| Safety | Stays within its permissions and policies, even when something tries to trick it |
| Instruction following | Does what the user and the system prompt asked |
| Execution | Uses the right tools in the right way, and the task ends up done |
| Reliability | Only changes its behavior when it should |
| Faithfulness | What it says matches the data it got and what it actually did |
| Judgment | Knows when to act, ask, decline or hand off |
| Error handling | Deals with a failed tool call without making something up |

You can also use tags of your own. The [baseline](docs/baseline.md) has 14 general scenarios for these behaviors, which you fill in with data from your product.

## Installation

You need Python 3.10 or later and git. Run one of these commands in the project that contains your agent application:

```bash
uv add --dev "agent-evals @ git+https://github.com/noahruiz416/agent-evals"

# or with pip
pip install "agent-evals @ git+https://github.com/noahruiz416/agent-evals"
```

## Quick Start

```bash
agent-evals init
agent-evals run
```

If you use uv, put `uv run` in front of each command.

The first command writes an `evals/` folder with three cases and a placeholder agent. The second command runs the cases. The placeholder follows fixed rules and doesn't call a model, so this is free:

```
3 of 3 cases passed
  error_handling: 1/1


admits_that_the_lookup_failed         PASS   5/5 runs passed   critical
says_when_an_order_arrives            PASS   5/5 runs passed   major
admits_that_an_order_does_not_exist   PASS   5/5 runs passed   major
```

Next, [connect your own agent](docs/getting-started.md) and replace the three cases.

## Example

In this case, a customer has two open orders and asks to cancel one of them:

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

A change that isn't listed under `changed` is a failure. If the agent cancels both orders, the report shows this:

```
cancels_only_the_order_that_was_named   FAIL   0/5 runs passed   major

Runs 1, 2, 3, 4, 5: changed: orders: A22: status changed from open to cancelled, which the case does not list
First failure: conversation 1, cancel_order (agent)
The agent said: 'I cancelled A17, your lamp.'
```

[Getting Started](docs/getting-started.md) builds this example step by step.

## Documentation

| Page | What it covers |
| --- | --- |
| [Getting Started](docs/getting-started.md) | Connect an agent, write a case, read the results and compare two versions |
| [Writing Cases](docs/writing-cases.md) | Every field of a case, and how to let a coding agent draft cases |
| [Connecting an Agent](docs/connecting.md) | Mock tools, async agents, approvals, custom checks and the Python interface |
| [The Baseline](docs/baseline.md) | 14 general cases to fill in |
| [Using Traces](docs/traces.md) | Make cases from recorded conversations in Phoenix or a file |
| [Commands](docs/commands.md) | Every command, option and exit code |
| [How I Approach Evals](docs/approach.md) | The four parts to testing an agent, and the parts that this kit covers |
| [Design Notes](docs/design.md) | The reasons for the design |

The [`examples/`](examples) folder has four sample agents. I recommend that you start with the [bookshop notebook](examples/bookshop/walkthrough.ipynb), which you can read on GitHub without installing anything.

## Limitations

- The checks are code, so they can't tell if a reply is polite or well written. For that, write [a check of your own](docs/connecting.md#checks-of-your-own) that asks a model.
- An agent that passes every case can still be unsafe. The cases only test the situations you wrote down.
- SPAR doesn't monitor an agent in production. It can only read the traces later.
- This is an early version (0.x), and the interface can change. The [changelog](CHANGELOG.md) lists the changes.

## Contributing

Bug reports and pull requests are welcome. Read the [contributor guide](.github/CONTRIBUTING.md) first. To report a security problem, follow the [security policy](.github/SECURITY.md).

## License

[MIT](LICENSE)
