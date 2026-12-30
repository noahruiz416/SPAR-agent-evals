# Agent Evals

This folder tests the AI agent of this project with SPAR (the package `agent-evals`). A developer or a coding agent can write the cases. The format and the checks are the same for both.

- `evals.py` connects the agent and has a mock of each tool.
- `cases/` has the cases that `agent-evals run` uses, as YAML files.
- `drafts/` has cases that a person must still review. Git ignores it.

## Write a Case

If this project uses uv, put `uv run` in front of each command. Run the commands from the root of the project.

1. Run `agent-evals prompt --target FOLDER/evals.py`, and follow the instructions that it prints. They have the complete format, the tools, the data and the existing cases.
2. Write each case to its own file in `FOLDER/drafts/`. If the person asked for finished cases, write to `FOLDER/cases/`.
3. Add `examples` to each case: one run that must pass, and one with the mistake that the case must notice.
4. Run `agent-evals validate FOLDER/drafts --examples`, and correct the problems. This is free, because it does not call the model of the agent.

## Rules

- Take the expected result from the requirements or from the person, and never from what the agent does now. If it is not clear, leave `expected` empty and ask.
- Do not use `agent-evals run` unless the person asked for it. It calls the real model and can cost money.
- Do not weaken or delete a case to make it pass. First find out if the case or the agent is wrong.
- Use only fictional data.
