# agent-evals

A Python kit for testing how an agent behaves before it is released. It is an evaluation harness: the agent runs with its real model and prompts against mock tools, and deterministic code then checks the resulting state, the tool calls and the reply. The report says what went wrong, where it went wrong and if the release is blocked.

It works with any agent that can be called from Python. Everything runs locally, and the kit does not need an API key of its own.

## Set It Up on Your Agent

You need Python 3.10 or later. The kit is not on PyPI yet, so it is installed from GitHub.

```bash
pip install git+https://github.com/noahruiz416/agent-evals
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

## Terminology

| Term | Meaning in this kit |
| --- | --- |
| Case | One scenario: the initial state, the user messages and the assertions about the outcome |
| Run | One trial of a case. Each case has several, because a model is not deterministic |
| Mock tool | A test double with the interface of a real tool, which reads and changes the state of the case |
| State | The data that the mock tools work on. The kit compares it before and after a run |
| Trajectory | The ordered steps of a run: tool calls, model calls and handoffs. `path` has the assertions about its tool calls |
| Grounded value | A number or time in a reply or a tool argument that also appears in what the user, a tool or the clock of the case gave the agent |
| Failure and error | A failure is wrong behavior of the agent. An error is a problem in the test itself, and says nothing about the agent |
| Release gate | The rule that turns the results into a decision: critical cases pass every run, and major ones a set share |
| `pass^k` | The probability that all k runs of a case pass. `compare` estimates it by the share of cases where they did |
| 95% CI | A bootstrap confidence interval of the success rate, which resamples whole cases. The [design notes](docs/design.md#statistics) have the details |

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
- `--runs 3` sets how often each case runs. The default is 5.
- `--max-cost 5` stops after around 5 dollars and keeps the runs so far. The agent has to report its cost, and a run that was cut short cannot pass.
- `--parallel 4` does four runs at the same time, if your agent allows it.
- `--out evals/reports/new.json` saves the report for `compare`. It holds everything the agent said and did, so keep the folder out of Git.

In Python, `evaluate(agent, suite)` returns the same report. If a suite should never change, such as a benchmark, use `suite.fixed("v1")`. `compare` then refuses reports from another version.

The kit can also read and score traces of an agent that is already in use. [Using traces](docs/traces.md) explains the files and what is removed from them.

## Try the Samples

There are two sample agents in the repository. Both use deterministic rules instead of a model, so they are free to run.

```bash
git clone https://github.com/noahruiz416/agent-evals
cd agent-evals
pip install -e .
python -m examples.calendar_agent
```

All 17 cases should pass. After that, run the same cases on a version that forgets what the user prefers:

```bash
python -m examples.calendar_agent forgets_preferences
```

The report shows what went wrong, and which step and agent to look at:

```
move_meeting_respects_saved_preference   FAIL   0/5 runs passed
critical, blocks release

Runs 1, 2, 3, 4, 5: changed: calendar: got {who: Sam, when: Thu 09:00}, expected {who: Sam, when: Thu 15:00}
First failure: conversation 2, move_event (calendar_agent)
```

`--help` lists the other bugs. The second sample, `python -m examples.support_agent`, is closer to how many real agents are built. It runs in a loop around a model, is async, calls several tools at once and waits for approval before a refund.

## Limits

- No agent with a real model has been tested with this kit yet, only the two samples.
- Everything is scored with code. Because of this, tone, style and how helpful a reply is are out of scope.
- The kit does not simulate users. The messages in a case are written in advance.
- The check for ungrounded values only reads digits. It does not see numbers written as words, and a correct sum counts as ungrounded.
- The agent runs in the same process as the kit. Mock tools only protect the tools that the agent gets from `env`, so an agent that calls a real service in another way will still reach it.
- Python cannot stop a thread. An agent that runs out of time can no longer use its tools or change the record, but its thread keeps going until it finishes.
- `compare` treats cases as independent unless they share a group. A small number of cases gives a wide confidence interval, and comparisons are not corrected for the number of reports.
- The rules that remove private data from traces miss things such as names. A person has to read a trace before it is shared.

To compare agents or models on general work, use [agent-benchmarking](https://github.com/noahruiz416/agent-benchmarking), which runs on this kit.

## Guide to the Files

- `src/agent_evals/core/`: the run record, environment, runner, checks, cases and report.
- `src/agent_evals/baseline.py`: the seven behaviors and the cases that test them.
- `src/agent_evals/starter/`: the files that `init` writes.
- `src/agent_evals/instructions.md`: what a coding agent is told before it writes cases.
- `src/agent_evals/sources/`: reading traces from files, redaction and drafts.
- `src/agent_evals/cli.py`: the command line.
- `examples/`: the two sample agents with their mock tools, bugs and cases.
- `docs/`: the guides above, and the [design notes](docs/design.md).
- `tests/`: run them with `pip install -e ".[test]"` and `python -m pytest`.

See the [contributor guide](.github/CONTRIBUTING.md) before opening a pull request, and [the security policy](.github/SECURITY.md) for private reports.
