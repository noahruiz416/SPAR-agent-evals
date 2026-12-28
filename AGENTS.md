# Instructions for coding agents

A Python package that describes, runs and scores tests for any agent. The [README](README.md) explains what it does, [docs/design.md](docs/design.md) explains the decisions behind it, and the [contributor guide](.github/CONTRIBUTING.md) covers pull requests and what belongs in Git.

## Rules

- The core cannot depend on an agent framework, a model provider or a hosted service. It does not know what safety or memory is, since those are tags and setup data.
- The core never imports an adapter, the baseline, a judge or the cases of a user. If a new agent needs a special case in the core, fix the design first.
- A problem in the kit, a mock tool or a case is an error, and never a failure of the agent. A check that is missing data returns n/a, and never passes.
- An unknown token count or cost is `None`, and never 0.
- Keep the public interface in `src/agent_evals/__init__.py` small.
- The kit reports results. It does not decide what a team does with them.
- Score with code. LLM judges are only for what code cannot settle, and they stay out of the core.
- Never commit API keys, real traces, or personal or work data. Every example has to be synthetic and generic.
- Use the terms in [docs/terminology.md](docs/terminology.md), in code, docs and error messages alike.
- Ask before running anything that costs money.
- Add changes that a user would notice to [CHANGELOG.md](CHANGELOG.md). The version is in `src/agent_evals/__init__.py`, and in a badge in the README.

## Where to start

| Change | Files |
| --- | --- |
| Running and scoring | [`runner.py`](src/agent_evals/core/runner.py), [`scoring.py`](src/agent_evals/core/scoring.py), [`checks.py`](src/agent_evals/core/checks.py) |
| Mock tools and starting data | [`environment.py`](src/agent_evals/core/environment.py) |
| What `init` writes | [`starter`](src/agent_evals/starter) |
| Prompt for coding agents that write cases | [`prompt.md`](src/agent_evals/prompt.md), [`docs/writing-cases.md`](docs/writing-cases.md#let-a-coding-agent-draft-them) |
| Case format | [`cases.py`](src/agent_evals/core/cases.py), [`changes.py`](src/agent_evals/core/changes.py), [`docs/writing-cases.md`](docs/writing-cases.md) |
| Baseline | [`baseline.py`](src/agent_evals/baseline.py), [`docs/baseline.md`](docs/baseline.md) |
| Traces | [`sources`](src/agent_evals/sources), [`docs/traces.md`](docs/traces.md) |
| Diagrams, which are written by hand | [`docs/images`](docs/images) |
| Command line | [`cli.py`](src/agent_evals/cli.py) |

## Checks

Run these from the root with Python 3.10 or later. None of them call a model.

- `pip install -e ".[test]"` installs the package and pytest.
- `python -m pytest` runs the tests.
- `pip install -e ".[test,integrations]"` also installs LangChain, Google ADK and the Phoenix client. Without them, `tests/test_frameworks.py` is skipped.
- `agent-evals run examples.calendar_agent.evals` runs a sample through the command line.
- `python -m examples.calendar_agent` and `python -m examples.support_agent` run the samples, and `--help` lists the bugs that can be switched on.
