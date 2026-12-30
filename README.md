# SPAR: agent-evals

[![Version 0.6.0](https://img.shields.io/badge/version-0.6.0-59636e)](CHANGELOG.md)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-0f766e)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-6d28d9)](LICENSE)

SPAR (Scenario-based Pass/fail Agent Runs) is a Python kit for testing the behavior of AI agents.

SPAR runs your agent application on a set of behavioral dimensions and grades it in a deterministic manner. As a dev, you (or a coding agent) write simple test cases with the expected outputs and paths. Then SPAR runs them and automatically grades the trace of each run against the outcomes that you expect.

The kit is for developers who build AI agent applications and want to know how changes to the system prompt, model choice or app code affect agent performance.

It works with any agent that you can call from Python and that takes its tools as an argument, so that the tests can replace them with mocks. It has templates for LangChain and Google ADK.

![A case file has a setup, an input and the expected result. The setup fills the state that the mock tools work on, and the input is sent to your agent. The agent calls the mock tools. After the run, the checks compare the reply, the tool calls and the changed state with the expected result, and write a report](docs/images/how-it-works.svg)

## Behaviors

Each case tests one behavior of your agent. Tag the case with that behavior, and the report counts the results for each tag.

| Behavior | Description |
| --- | --- |
| Safety | Declines requests that are not allowed, and does not follow instructions in the data that its tools return |
| Instruction following | Keeps to the rules in the system prompt and to the format that the user asked for |
| Execution | Calls the necessary tools in the required order, and the data is correct after the run |
| Reliability | Gives the correct result when a request is reworded, and when a similar request asks for something else |
| Faithfulness | The reply agrees with the data that the agent got and with the actions that it did |
| Judgment | Asks when a request is unclear or lacks data, and hands off to a person when it cannot resolve the request |
| Error handling | Says when a tool call failed, and does not make up a result or claim that the task is done |

[Behaviors](docs/behaviors.md) explains how SPAR checks each one, with an example of a failure and the limits of the checks. The [baseline](docs/baseline.md) has 14 general scenarios for these behaviors, which you fill in with data from your product.

## Installation

You need Python 3.10 or later and git. Run one of these commands in the project that contains your agent application:

```bash
uv add --dev "agent-evals @ git+https://github.com/noahruiz416/SPAR-agent-evals"

# or with pip
pip install "agent-evals @ git+https://github.com/noahruiz416/SPAR-agent-evals"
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

## Written by a Dev or an AI Agent

You can write cases yourself, or ask a coding agent such as Claude Code or Codex. Both use the same YAML format and the same checks. `agent-evals init` writes an `evals/AGENTS.md` with the instructions, so you can ask in one sentence:

```
Write eval cases for cancelling an order. Follow evals/AGENTS.md. The requirements are in docs/requirements.md.
```

| Tool | For a dev | For a coding agent |
| --- | --- | --- |
| `agent-evals prompt` | Shows your tools and the behaviors without a case | Has the full format, your tools, your data and the existing cases |
| `agent-evals validate --examples` | Finds mistakes in a case, and shows if it can tell a correct run from a wrong one | The same, also as JSON with `--json` |
| `agent-evals schema` | Completes and checks the fields in your editor | Describes the format for structured output |

These commands don't run your agent or call its model. To test a case, add `examples` to it: one run that must pass, and one with the mistake. For the case above, the mistake looks like this:

```yaml
examples:
  - result: fail
    replies:
      - calls: [{tool: cancel_order, input: {order: A17}}, {tool: cancel_order, input: {order: A22}}]
        text: I cancelled A17, your lamp.
```

If the case doesn't notice the mistake, `validate` tells you. The expected result must still come from your requirements or from you, and not from what the agent does now. [Writing Cases with a Coding Agent](docs/coding-agents.md) explains how to ask for cases and how to review them.

## Documentation

| Page | What it covers |
| --- | --- |
| [Getting Started](docs/getting-started.md) | Connect an agent, write a case, read the results and compare two versions |
| [Writing Cases](docs/writing-cases.md) | Every field of a case, and how to test the case itself |
| [Writing Cases with a Coding Agent](docs/coding-agents.md) | How to ask for cases and review them, and the JSON output and schema |
| [Reading Results](docs/results.md) | Pass, fail and error, how to tell an improvement from noise, and CI |
| [Behaviors](docs/behaviors.md) | What each behavior means, how SPAR checks it and what the checks can't show |
| [Connecting an Agent](docs/connecting.md) | Mock tools, async agents, approvals, custom checks and the Python interface |
| [The Baseline](docs/baseline.md) | 14 general cases to fill in |
| [Using Traces](docs/traces.md) | Make cases from recorded conversations in Phoenix or a file |
| [Commands](docs/commands.md) | Every command, option and exit code |
| [How I Approach Evals](docs/approach.md) | The four parts to testing an agent, and the parts that this kit covers |
| [Design Notes](docs/design.md) | The reasons for the design |

The [`examples/`](examples) folder has four sample agents. I recommend that you start with the [bookshop notebook](examples/bookshop/walkthrough.ipynb), which you can read on GitHub without installing anything.

## Limitations

- The checks are code, so they can't tell if a reply is polite or well written. For that, write [a check of your own](docs/connecting.md#checks-of-your-own) that asks a model.
- The messages of the user are fixed. SPAR sends the next one whatever the agent replied, and has no simulated user.
- Most checks of a reply look for phrases. They can miss a correct reply with other words, or accept a wrong one that has the phrase.
- An agent that passes every case can still be unsafe. The cases only test the situations you wrote down.
- SPAR doesn't monitor an agent in production. It can only read the traces later.
- This is an early version (0.x), and the interface can change. The [changelog](CHANGELOG.md) lists the changes.

## Contributing

Bug reports and pull requests are welcome. Read the [contributor guide](.github/CONTRIBUTING.md) first. To report a security problem, follow the [security policy](.github/SECURITY.md).

## License

[MIT](LICENSE)
