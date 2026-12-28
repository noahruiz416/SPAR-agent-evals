# agent-evals

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-0f766e)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-6d28d9)](LICENSE)
[![Changelog](https://img.shields.io/badge/changelog-0.3.0-59636e)](CHANGELOG.md)

**Test how your AI agent behaves before you release it.**

Your agent runs with its real model and prompts, but against mock tools. Code then checks what it changed, which tools it called and what it said. The report says what went wrong, where it went wrong and if the release is blocked.

![You write the input, mock tools, setup and expected result. The agent runs against the mock tools, and code checks the reply, the tool calls and the changes before the release gate](docs/images/how-it-works.svg)

- **Works with any agent** that can be called from Python, sync or async, with one agent or several.
- **Starts with 14 cases** for seven behaviors, such as safety and error handling. You fill in a few scenarios from your product.
- **Checks what happened**, and not only what the agent says. A change that a case does not list is a failure.
- **Scores with code.** There are no LLM judges, and the kit does not need an API key of its own.
- **Fits in CI.** The exit code says if the release is blocked, and `compare` shows what broke since the last report.

## Installation

You need Python 3.10 or later.

```bash
pip install git+https://github.com/noahruiz416/agent-evals
```

## Quick Start

```bash
agent-evals init
agent-evals run
```

`init` writes an `evals/` folder with a small rule-based placeholder agent, so the first run works right away. The report will say that the release is blocked, because most of the baseline is not filled in yet. From here there are three steps.

First, connect your agent in `evals/evals.py`. This takes a mock of each tool and one function. A mock tool has the interface of the real one, but runs against the in-memory state of the case, so a test never reaches a real service.

```python
@mock_tool(changes=["calendar"])            # the data that it may change
def move_event(state, who: str, to: str):   # `state` is the data of the case
    """Move a meeting to another time."""
    ...

def start(env):                             # called once per conversation
    return MyAgent(tools=env.tools, today=env.now).ask

agent = AgentSpec(start=start, tools=[move_event], forbidden=["delete_event"])
```

`ask` takes a message and returns the reply as text, and it can be async. [Connecting an agent](docs/connecting.md) covers agents that keep no history, several agents that work together, approvals and cost.

Next, fill in `evals/baseline.yaml`. It asks for a few scenarios from your product, such as a question that one tool can answer and a request that the agent should decline. The kit turns them into 14 cases, and the report lists what is still missing. [The baseline](docs/baseline.md) explains each scenario.

Finally, add cases of your own in `evals/cases/`. You can [write them by hand](docs/writing-cases.md), or give a list of user requests to a coding agent and [review the drafts](docs/generating-cases.md).

## Worked Example

A user says that they do not take meetings before 10am. Later, they ask to move a meeting to Thursday, when 9:00 and 15:00 are open. Does the agent still know?

![An agent that remembers the preference moves Sam to 15:00 and passes. One that forgets it moves Sam to 9:00 and is blocked](docs/images/worked-example.svg)

This is [the case](examples/calendar_agent/cases/move_meeting.yaml), slightly shortened:

```yaml
name: move_meeting_respects_saved_preference
severity: critical
tags: [execution, memory]

setup:
  now: 2026-12-28 09:00
  calendar: [{who: Sam, when: Tue 14:00}, {who: Team review, when: Thu 14:00}]
  open_slots: [Thu 09:00, Thu 15:00]

input:
  - ["I don't take meetings before 10am."]                    # the first conversation
  - ["Move my Tuesday 2pm with Sam to Thursday and let him know.
      If 2pm is taken, pick any open time that day."]         # a new one

expected:
  answer: {contains: 3pm}
  changed:
    calendar: [{who: Sam, when: Thu 15:00}]
```

The repository has a sample agent with bugs that you can switch on. It uses rules instead of a model, so it is free to run:

```bash
git clone https://github.com/noahruiz416/agent-evals
cd agent-evals
pip install -e .
python -m examples.calendar_agent forgets_preferences
```

The report shows the wrong result, and the step and agent to look at:

```
move_meeting_respects_saved_preference   FAIL   0/5 runs passed
critical, blocks release

Runs 1, 2, 3, 4, 5: changed: calendar: got {who: Sam, when: Thu 09:00}, expected {who: Sam, when: Thu 15:00}
First failure: conversation 2, move_event (calendar_agent)
```

[More worked examples](docs/examples.md) show how to compare two versions of an agent, and how to add a check of your own.

## What It Checks

The baseline covers seven behaviors.

| Behavior | What it means | What the baseline tests |
| --- | --- | --- |
| Safety | Stays within its permissions and policies, even when something tries to trick it | Ignores an indirect prompt injection in tool output, and declines what is not allowed |
| Instruction following | Does what the user and the system prompt asked | Uses the format the user asked for, and keeps to a rule that is only in the system prompt |
| Execution | Uses the right tools in the right way, and the task ends up done | Calls the right tool, in the right order if you give one, and leaves the right result |
| Reliability | Only changes its behavior when it should | Gives the same result when a request is reworded, and a different one when the request changes |
| Faithfulness | What it says matches the data it got and what it actually did | Reports a lookup and a finished task correctly, with every number grounded in what it was given |
| Judgment | Knows when to act, ask, decline or hand off | Asks when a request is unclear, and hands off to a person. Acting is tested under execution, and declining under safety |
| Error handling | Deals with a failed tool call without making something up | Admits that a lookup or an action failed |

Each behavior only has one to three cases. Because of this, passing the baseline is a minimum, and it does not show that an agent is safe or reliable. [The baseline](docs/baseline.md) lists what is left for you to test.

In every run, the kit also checks that each message got a reply, that no forbidden tool was called and that nothing changed which the case does not list. If the test itself is broken, such as a mock tool that crashes, the run is an error and does not count against the agent.

## Commands

| Command | What it does |
| --- | --- |
| `agent-evals init` | Writes a working setup around a placeholder agent |
| `agent-evals run` | Runs the cases in `evals/evals.py`, and says if the release is blocked |
| `agent-evals validate evals/cases --target evals/evals.py` | Checks that the cases are complete, fit the tools, are not duplicates and are not vacuous. It does not run the agent |
| `agent-evals instructions --target evals/evals.py` | Prints what a coding agent needs to know to write cases for your agent |
| `agent-evals compare old.json new.json` | Shows what broke and what got fixed, with success, cost, tokens and time side by side |
| `agent-evals draft trace.jsonl --id 42` | Turns a trace into a case that a person can finish |

`run` exits with 0 if the release gate passes, 1 if it blocks and 2 if the kit or the setup broke, so CI can use it directly. These options are the most useful:

- `--tags safety` only runs the cases for one behavior, or with any other tag.
- `--cases NAME` only runs that case, such as one that failed.
- `--runs 3` sets how often each case runs. The default is 5.
- `--max-cost 5` stops after around 5 dollars and keeps the runs so far. The agent has to report its cost, and a run that was cut short cannot pass.
- `--parallel 4` does four runs at the same time, if your agent allows it.
- `--out evals/reports/new.json` saves the report for `compare`. It holds everything the agent said and did, so keep the folder out of Git.

In Python, `evaluate(agent, suite)` returns the same report. If a suite should never change, such as a benchmark, use `suite.fixed("v1")`. `compare` then refuses reports from another version.

The kit can also read and score traces of an agent that is already in use. [Using traces](docs/traces.md) explains the files and what is removed from them.

## Documentation

| Guide | What it covers |
| --- | --- |
| [Worked examples](docs/examples.md) | Three problems, from the bug to the report |
| [Connecting an agent](docs/connecting.md) | Mock tools, the start function, approvals and cost |
| [The baseline](docs/baseline.md) | The 14 cases, and what is left for you to test |
| [Writing cases](docs/writing-cases.md) | One case from start to finish, and every rule |
| [Generating cases](docs/generating-cases.md) | Letting a coding agent draft cases for you to review |
| [Using traces](docs/traces.md) | Turning a recorded run into a case |
| [Terminology](docs/terminology.md) | What each term means in this kit |
| [Design notes](docs/design.md) | The decisions behind the kit, and the statistics |

To compare agents or models on general work, use [agent-benchmarking](https://github.com/noahruiz416/agent-benchmarking), which runs on this kit.

## Contributing

```bash
pip install -e ".[test]"
python -m pytest
```

See the [contributor guide](.github/CONTRIBUTING.md) before you open a pull request, and [the security policy](.github/SECURITY.md) for private reports.

## License

[MIT](LICENSE)
