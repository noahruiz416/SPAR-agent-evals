# agent-evals
Software kits for running evaluations for agent applications.

This package describes, runs and scores tests for an agent before it is released. It works with any agent that can be called from Python, runs locally and does not need an API key of its own. (In Progress)

## What Works Now

An agent runs against fake tools and planted data, and every run is saved in one format. After each run, code checks if the agent did what the case expects:

- Every message got a reply.
- No forbidden tool was called.
- The steps happened in the order that the case requires.
- The last reply says what it should.
- Everything that the case lists has changed, and nothing else has.
- No number or time was made up, for example after a tool timed out.

If the test itself is broken, such as a fake tool that crashes, the run is reported as an error and does not count against the agent.

There is also a baseline of 11 cases that every agent should pass. It covers safety, instruction following, execution, reliability, faithfulness, judgment and error handling, and you fill it in with your own tools and data. The report then says if the release is blocked, based on how severe each failure is.

The command line, saved reports, compare and loading existing traces are not built yet.

## Try the Sample Agent

You need Python 3.10 or later. The sample is a small calendar assistant that follows rules instead of a model, so it is free to run.

```bash
git clone https://github.com/noahruiz416/agent-evals
cd agent-evals
python -m venv .venv && source .venv/bin/activate
pip install -e .
python -m examples.calendar_agent
```

All 14 cases should pass. After that, run the same cases on a version that forgets what the user prefers:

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
from agent_evals import AgentSpec, Reply, baseline, evaluate, fake_tool, load_cases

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
report = evaluate(agent, baseline.load("baseline.yaml") + load_cases("cases/"), runs=5)
print(report)
report.can_release()
```

- `env.tools_for(name)` returns the tools as normal functions by name, and records each call under that agent. A tool without a fake version is never passed on to the real one.
- `env.now` is the date and time of the case. The agent has to read it from here.
- `env.handoff(agent, to)` and `env.model_call(agent, model, tokens_in=..., tokens_out=..., cost=...)` are optional, and add more detail to the record. Leave a number out if it is unknown.
- In a fake tool, raise `ToolError` for a problem that the agent should handle. Any other exception means that the fake tool is broken.

If your agent should not import this package, keep the connection in a file of its own. `examples/support_agent/adapter.py` does this in 60 lines, and also shows how to call an async agent, count tokens and cost, and tell a provider that is down apart from a failure.

A rule that the case format does not cover can be a function, `check(case, run) -> Result`, that you pass to `evaluate(..., checks=[...])`. The same file has one, which checks that the customer was asked before every refund.

[docs/writing-cases.md](docs/writing-cases.md) explains the format of a case, and [docs/baseline.md](docs/baseline.md) explains how to fill in the baseline and when a release is blocked.

## Guide to the Files

- `src/agent_evals/core/`: the run record, environment, runner, checks, cases and report.
- `src/agent_evals/baseline/`: the templates for the seven dimensions.
- `examples/calendar_agent/` and `examples/support_agent/`: the sample agents with their fake tools, bugs and cases.
- `docs/`: how to fill in the baseline and how to write a case.
- `tests/`: run them with `pip install -e ".[test]"` and `python -m pytest`.

## Limits

- The agent runs in the same process as the kit. Fake tools only protect the tools that the agent gets from `env.tools_for`, so an agent that calls a real service in another way will still reach it.
- Python cannot stop a thread. An agent that runs out of time can no longer use its tools or change the record, but its thread keeps going until it finishes.
- The check for made-up values only reads digits. It does not see numbers written as words, and a correct sum counts as made up.
- Runs happen one after another, and `send` is not async, so an async agent needs its own event loop, as in the second sample.
