# Instructions for coding agents

A Python package that describes, runs and scores tests for any agent. The [README](README.md) explains what it does, [docs/design.md](docs/design.md) explains the decisions behind it, and the [contributor guide](.github/CONTRIBUTING.md) covers pull requests and what belongs in Git.

## Where Things Are

- `core/environment.py` runs the mock tools, `core/runner.py` runs the agent, and `core/checks.py` and `core/changes.py` decide what passed.
- `starter/` is what `init` writes, and `prompt.md` is what `prompt` prints.
- The contributor guide has [a map of the code](.github/CONTRIBUTING.md#structure-of-the-code). The pictures in `docs/images/` are plain SVG.

## Rules

- The core cannot depend on an agent framework, a model provider or a hosted service. Safety and memory are only tags and setup data to it.
- The core never imports an adapter, the baseline, a judge or the cases of a user. If a new agent needs a special case in the core, fix the design first.
- A problem in the kit, a mock tool or a case is an error, and never a failure of the agent. A check that is missing data returns n/a, and never passes.
- An unknown token count or cost is `None`, and never 0.
- Keep the public interface in `src/agent_evals/__init__.py` small.
- The kit reports results. It does not decide what a team does with them.
- Score with code. LLM judges are only for what code cannot settle, and they stay out of the core.
- Never commit API keys, real traces, or personal or work data. Every example has to be synthetic and generic.
- Use the terms in [docs/writing-cases.md](docs/writing-cases.md#terms), in code, docs and error messages alike.
- Ask before running anything that costs money.
- Add changes that a user would notice to [CHANGELOG.md](CHANGELOG.md). The version is in `src/agent_evals/__init__.py`.

## Writing

These rules cover the docs, docstrings, error messages, commits and pull requests. They follow the owner's own writing.

- Start with what something is and who it is for. Do not open with a story, a scene or a slogan.
- Write full sentences in plain and formal English, without contractions. Give the reason for a choice.
- Use connectors such as "However" and "Because of this" where the logic needs them, and at most one of each in a section. Do not number steps with "First", "Next" and "After this" if the order is already clear.
- Leave out sentences that announce the next one or repeat the last one, such as "This page explains" or "The chart below shows why this matters".
- Use plain headings that name the topic, such as "Installation" or "Limitations".
- Give the exact number, and say directly what does not work or was not tested.
- Do not use em dashes, clipped fragments, emoji, "not just X, but Y" or words such as "seamless", "robust" and "powerful".
- The [humanizer](https://github.com/blader/humanizer) skill has more examples of what to remove. If it disagrees with these rules, follow these rules.

## Checks

Run these from the root with Python 3.10 or later. None of them call a model.

- `pip install -e ".[test]"` installs the package and pytest.
- `python -m pytest` runs the tests.
- `pip install -e ".[test,integrations]"` also installs LangChain, Google ADK and the Phoenix client. Without them, `tests/test_frameworks.py` is skipped.
- `agent-evals run examples.calendar_agent.evals` runs a sample through the command line.
- `python -m examples.calendar_agent` and `python -m examples.support_agent` run the samples, and `--help` lists the bugs that can be switched on.
