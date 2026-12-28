# Coding map

Read the [repository rules](../AGENTS.md), then choose the row for your change. Consult the [handoff](HANDOFF.md) for current work and the [writing guide](WRITING_STYLE.md) for prose.

| Task | Start here |
| --- | --- |
| Scoring and execution | [`src/agent_evals/core/scoring.py`](../src/agent_evals/core/scoring.py), [`src/agent_evals/core/runner.py`](../src/agent_evals/core/runner.py) |
| Public API and CLI | [`src/agent_evals/__init__.py`](../src/agent_evals/__init__.py), [`src/agent_evals/cli.py`](../src/agent_evals/cli.py) |
| Cases | [`docs/writing-cases.md`](../docs/writing-cases.md), [`examples`](../examples) |
| Traces and baselines | [`docs/traces.md`](../docs/traces.md), [`docs/baseline.md`](../docs/baseline.md) |
| Regression tests | [`tests`](../tests) |

## Commands

Run these from the root with Python 3.10 or later. None of them call a model.

- `pip install -e ".[test]"` installs the package and pytest.
- `python -m pytest` runs the tests, in around 5 seconds.
- `agent-evals run examples.calendar_agent.evals` runs a sample through the command line, and `agent-evals --help` lists the other commands.
- `python -m examples.calendar_agent` and `python -m examples.support_agent` run the sample cases on the correct agents, and `--help` lists the bugs that can be switched on.
