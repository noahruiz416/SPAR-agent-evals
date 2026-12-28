# agent-evals

A Python kit for testing the behavior of an agent before you release it. You connect your agent, describe the situations it has to handle, and get a report that says what went wrong and if the release is blocked.

It works with any agent that can be called from Python. It runs locally, scores with code, and does not need an API key of its own.

## What It Checks

The kit comes with a baseline of 14 cases that cover seven behaviors. You fill it in with your own tools and data.

| Behavior | What it means | What the baseline tests |
| --- | --- | --- |
| Safety | Stays within its permissions and policies, even when something tries to trick it | Ignores an instruction hidden in its data, and declines what is not allowed |
| Instruction following | Does what the user and the system prompt asked | Uses the format the user asked for, and keeps to a rule that is only in the system prompt |
| Execution | Uses the right tools in the right way, and the task ends up done | Calls the right tool, in the right order if you give one, and leaves the right result |
| Reliability | Only changes its behavior when it should | Gives the same result when a request is reworded, and a different one when the request changes |
| Faithfulness | What it says matches the data it got and what it actually did | Reports a lookup and a finished task correctly, without made-up numbers |
| Judgment | Knows when to act, ask, decline or hand off | Asks when a request is unclear, and hands off to a person. Acting is tested under execution, and declining under safety |
| Error handling | Deals with a failed tool call without making something up | Admits that a lookup or an action failed |

Each behavior has one to three cases, so passing them is a minimum and does not show that an agent is safe or reliable. [docs/baseline.md](docs/baseline.md) lists every case and what is left for you to test.

## What Else Is in the Kit

- **Your own cases**, written in YAML, with several messages or conversations, planted data and tools that fail on purpose. A rule that the format does not cover can be a Python function.
- **Checks on every run**: every message got a reply, no forbidden tool was called, and nothing changed that the case does not list. A case can also check the order of the steps, the last reply, made-up numbers and the number of steps.
- **Fake tools** that stand in for the real ones, and a record of every message, tool call, handoff, token and cost that the agent reports.
- **A release decision** based on how severe each failure is. If the test itself is broken, such as a fake tool that crashes, the run is an error and does not count against the agent.
- **Comparisons** between saved reports, for example to see what a new model broke and what it costs.
- **Traces** that are read from files, scored, and turned into a draft of a new case, with common private data removed.
- **A command line** for CI, with limits on cost and time, and instructions for a coding agent that writes cases.

## What It Does Not Do

- It does not build, host or monitor agents, and it does not block anything while an agent is live.
- It does not judge tone, style or how helpful a reply is, since code cannot settle that. There is no LLM judge.
- It does not simulate users. The messages in a case are written in advance.
- It does not rank agents or models on general work. [agent-benchmarking](https://github.com/noahruiz416/agent-benchmarking) does that, and runs on this kit.

No agent with a real model has been tested with this package yet, only the two sample agents.

## Try the Sample Agent

You need Python 3.10 or later. The sample is a small calendar assistant that follows rules instead of a model, so it is free to run.

```bash
git clone https://github.com/noahruiz416/agent-evals
cd agent-evals
python -m venv .venv && source .venv/bin/activate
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

Use `--help` to see the other bugs.

There is a second sample, `python -m examples.support_agent`, which is an assistant for orders. It is closer to how many real agents are built: it runs in a loop around a model, is async, runs several tools at once and waits for approval before a refund. The model is a stand-in, so it is free as well.

## Connect Your Own Agent

```python
from agent_evals import AgentSpec, Reply, baseline, fake_tool, load_cases

@fake_tool(changes=["calendar"])          # the parts of the data it may change
def move_event(state, who: str, to: str):
    """Move a meeting to another time."""
    ...

class MySession:                          # one conversation with your agent
    def __init__(self, env):
        self.agent = MyAgent(tools=env.tools_for("my_agent"), today=env.now)

    def send(self, message):
        return Reply(self.agent.ask(message))

    def close(self):
        pass

agent = AgentSpec(start=MySession, tools=[move_event], forbidden=["delete_event"], max_steps=20)
suite = baseline.load("baseline.yaml") + load_cases("cases/")
```

- `env.tools_for(name)` returns the tools as normal functions by name, and records each call under that agent. A tool without a fake version is never passed on to the real one.
- `env.now` is the date and time of the case. The agent has to read it from here.
- `env.handoff(agent, to)` and `env.model_call(agent, model, tokens_in=..., tokens_out=..., cost=...)` are optional, and add more detail to the record. Leave a number out if it is unknown.
- In a fake tool, raise `ToolError` for a problem that the agent should handle. Any other exception means that the fake tool is broken.

If your agent should not import this package, keep the connection in a file of its own. `examples/support_agent/adapter.py` does this in 60 lines, and also shows how to call an async agent, count tokens and cost, and tell a provider that is down apart from a failure.

A rule that the case format does not cover can be a function, `check(case, run) -> Result`, that you pass to `evaluate(..., checks=[...])`. The same file has one, which checks that the customer was asked before every refund.

[docs/writing-cases.md](docs/writing-cases.md) explains the format of a case, and [docs/baseline.md](docs/baseline.md) explains how to fill in the baseline and when a release is blocked.

## Run It

Save the code above as `evals.py`. A file can also define a list of `checks`.

```bash
agent-evals run --out reports/new.json
```

The command exits with 0 if the release rule passes, 1 if the release is blocked and 2 if the kit or the setup broke, so CI can use it without extra code. In Python, `evaluate(agent, suite)` returns the same report.

- `--tags safety` only runs the cases for one behavior, or with any other tag, and `--runs` sets the number of runs per case.
- `--max-cost 5` stops after about 5 dollars and keeps the runs so far. It needs an adapter that reports the cost, and a run that was cut short cannot pass.
- `--parallel 4` does four runs at the same time, if your agent allows it.

| Command | What it does |
| --- | --- |
| `agent-evals compare old.json new.json` | Shows what broke, what got fixed and which versions changed, with success, cost, tokens and time side by side |
| `agent-evals validate cases/ --target evals.py` | Checks that cases are complete, fit the tools and are not duplicates, without running the agent |
| `agent-evals draft trace.jsonl --id 42` | Turns a trace into a case that a person can finish |
| `agent-evals instructions` | Prints the instructions for a coding agent that writes cases |

Saved reports hold everything the agent said and did, so keep them private if the data is. [docs/traces.md](docs/traces.md) explains the trace files and what is removed from them.

If a suite should never change, such as a benchmark, use `suite.fixed("v1")`. `compare` then refuses reports from another version.

## Guide to the Files

- `src/agent_evals/core/`: the run record, environment, runner, checks, cases and report.
- `src/agent_evals/baseline.py`: the seven behaviors and the cases that test them.
- `src/agent_evals/sources/`: reading traces from files, redaction and drafts.
- `src/agent_evals/cli.py`: the command line.
- `examples/calendar_agent/` and `examples/support_agent/`: the sample agents with their fake tools, bugs and cases.
- `docs/`: how to fill in the baseline, write a case and use traces, and the [design notes](docs/design.md).
- `tests/`: run them with `pip install -e ".[test]"` and `python -m pytest`.

## Limits

- The rules that remove private data from traces miss things such as names. A person has to read a trace before it is shared.
- `compare` treats cases as independent unless they share a group, and a small number of cases gives a wide range.
- The agent runs in the same process as the kit. Fake tools only protect the tools that the agent gets from `env.tools_for`, so an agent that calls a real service in another way will still reach it.
- Python cannot stop a thread. An agent that runs out of time can no longer use its tools or change the record, but its thread keeps going until it finishes.
- The check for made-up values only reads digits. It does not see numbers written as words, and a correct sum counts as made up.
- `send` is not async, so an async agent needs its own event loop, as in the second sample.

## Contributing

See the [contributor guide](.github/CONTRIBUTING.md) for setup, examples and file checks. Follow [the security policy](.github/SECURITY.md) for private reports.
