# Instructions for Coding Agents

agent-evals is a Python package for testing AI agents. The [README](README.md) explains what it does, the [design notes](docs/design.md) explain the decisions behind it, and the [contributor guide](.github/CONTRIBUTING.md) covers pull requests and what belongs in Git.

## Where Things Are

- `core/environment.py` runs the mock tools, `core/runner.py` runs the agent, and `core/checks.py` and `core/changes.py` decide what passed.
- `starter/` is what `init` writes, and `prompt.md` is what `prompt` prints.
- The contributor guide has [a map of the code](.github/CONTRIBUTING.md#how-the-code-fits-together). The pictures in `docs/images/` are plain SVG.

## Rules

- The core cannot depend on an agent framework, a model provider or a hosted service. It treats safety and memory only as tags and setup data.
- The core never imports an adapter, the baseline, a judge or the cases of a user. If a new agent needs a special case in the core, fix the design first.
- A problem in the package, a mock tool or a case is an error, and never a failure of the agent. A check that is missing data returns n/a, and never passes.
- An unknown token count or cost is `None`, and never 0.
- Keep the public interface in `src/agent_evals/__init__.py` small.
- The package reports results. It does not decide what a team does with them.
- Score with code. LLM judges are only for what code cannot settle, and they stay out of the core.
- Never commit API keys, real traces, or personal or work data. Every example has to be synthetic and generic.
- Use the terms in [docs/writing-cases.md](docs/writing-cases.md#terms) in code, docs and error messages.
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

- `pip install -e ".[test,lint]"` installs the package, pytest, ruff and mypy.
- `python -m pytest`, `ruff check .` and `mypy` all have to pass.
- `pip install -e ".[test,integrations,notebooks]"` also installs LangChain, Google ADK, the Phoenix client and what the notebook needs. Without them, the tests that need them are skipped.
- `agent-evals run examples.calendar_agent.evals` runs a sample through the command line.
- `python -m examples.calendar_agent` and `python -m examples.support_agent` run the samples, and `--help` lists the bugs that can be switched on.
