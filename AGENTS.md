# Instructions for Coding Agents

SPAR (Scenario-based Pass/fail Agent Runs) is a Python package for testing AI agents. The [README](README.md) explains what it does. The [design notes](docs/design.md) give the reasons for its design. The [contributor guide](.github/CONTRIBUTING.md) is about pull requests and the files that belong in Git.

## Where Things Are

- `core/environment.py` runs the mock tools, and `core/runner.py` runs the agent.
- `core/checks.py` and `core/changes.py` decide what passed.
- `core/examples.py` plays the `examples` of a case with a script in place of the agent. `validation.py` does the rest of `validate`, and `target.py` loads the `evals.py` of a user.
- `init` writes the files in `starter/`, and `instructions.md` as the `AGENTS.md` of the new folder. `prompt` prints `prompt.md`, with a description of the agent of the user from `cli.py`. `schema.py` has the format of a case as JSON Schema.
- To write cases, and not to work on the package, read [Writing Cases with a Coding Agent](docs/coding-agents.md).
- The contributor guide has [a map of the code](.github/CONTRIBUTING.md#how-the-code-fits-together). The pictures in `docs/images/` are plain SVG.

## Rules

- SPAR is the name of the project, and the repository is `SPAR-agent-evals`. The package and the command keep the name `agent-evals`. Do not rename them.
- The core must not depend on an agent framework, a model provider or a hosted service. For the core, safety and memory are only tags and setup data.
- The core must never import an adapter, the baseline, a judge or the cases of a user. If a new agent must have a special case in the core, correct the design first.
- A problem in the package, a mock tool or a case is an error. It is never a failure of the agent.
- A check with missing data returns n/a. It never passes.
- An unknown token count or cost is `None`, and never 0.
- If you add or change a field of a case, also change `schema.py`, `prompt.md` and [docs/writing-cases.md](docs/writing-cases.md). The tests compare the first two with the loader.
- `validate`, `prompt` and `schema` must never run the agent of a user or call its model.
- Keep the public interface in `src/agent_evals/__init__.py` small.
- The package reports results. It does not decide what a team does with them.
- Use code to score. Use LLM judges only for things that code cannot decide, and keep them out of the core.
- Never commit API keys, real traces, or personal or work data. Every example must be synthetic and generic.
- Use the terms in [docs/writing-cases.md](docs/writing-cases.md#terms) in code, docs and error messages.
- Ask before you run something that costs money.
- If a user can see a change, add it to [CHANGELOG.md](CHANGELOG.md). The version is in `src/agent_evals/__init__.py`.

## Writing

These rules are for the docs, docstrings, error messages, commits and pull requests. The style is a middle ground: the clarity of ASD-STE100 Simplified Technical English, in a natural voice. If a rule makes a sentence sound stiff, choose the natural sentence.

- Write short sentences. Aim for 20 words in an instruction and 25 in a description.
- Give one main instruction in each sentence. Start it with the verb, such as "Run" or "Set".
- Put a condition before the instruction: "If the case fails, read the report."
- Use the active voice and simple tenses. Write "The command prints a table", and not "A table is printed".
- Use plain words, and use the same word for the same thing. Use "must" for a rule and "can" for a possibility.
- Write the way you would explain it to a colleague: "so" and not "thus", "once" and not "one time", "you need" and not "you must have".
- Do not write more than six sentences in a paragraph. Use a list for steps or for more than three items.
- Common contractions such as "doesn't" are fine. Do not use em dashes, emoji, slogans or words such as "seamless", "robust" and "powerful".
- Start with what something is and who it is for. Use plain headings that name the topic.
- Give the exact number. Say directly what does not work and what was not tested.

## Checks

Run these commands from the root with Python 3.10 or later. They do not call a model.

- `pip install -e ".[test,lint]"` installs the package, pytest, ruff and mypy.
- `python -m pytest`, `ruff check .` and `mypy` must all pass.
- `pip install -e ".[test,integrations,notebooks]"` also installs LangChain, Google ADK, the Claude Agent SDK, the Phoenix client and the packages for the notebook. Without these packages, pytest skips the tests that use them.
- `agent-evals run examples.calendar_agent.evals` runs a sample from the command line.
- If you change `instructions.md`, copy the text to the `evals/AGENTS.md` of `bookshop` and `listing_scout`, with `evals` in place of `FOLDER`. A test compares them.
- `python -m examples.calendar_agent` and `python -m examples.support_agent` run the samples. Use `--help` to list the bugs that you can switch on.
