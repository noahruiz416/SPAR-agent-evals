# Agent evals

A Python package that describes, runs and scores tests for any agent. README.md explains what works now, and docs/writing-cases.md explains the format of a case.

## Commands

Run these from the root with Python 3.10 or later. None of them call a model.

- `pip install -e ".[test]"` installs the package and pytest.
- `python -m pytest` runs the tests, in around 5 seconds.
- `agent-evals run examples.calendar_agent.evals` runs a sample through the command line, and `agent-evals --help` lists the other commands.
- `python -m examples.calendar_agent` and `python -m examples.support_agent` run the sample cases on the correct agents, and `--help` lists the bugs that can be switched on.

## Rules

- The core cannot depend on an agent framework, a model provider or a hosted service. It does not know what safety or memory is, since those are tags and setup data.
- The core never imports an adapter, the baseline, a judge or the cases of a user. If a new agent needs a special case in the core, fix the design first.
- A problem in the kit, a fake tool or a case is an error, and never a failure of the agent. A check that is missing data returns n/a, and never passes.
- An unknown token count or cost is `None`, and never 0.
- Keep the public interface in `src/agent_evals/__init__.py` small.
- Score with code. LLM judges are only for what code cannot settle, and they stay out of the core.
- Use one pull request per step of the build order in HANDOFF.md.
- This repository is public. Never commit API keys, real traces, or personal or work data. Every example has to be made up and generic.
- Ask the owner before running anything that costs money.

## Working with other agents

Several AI tools work on this repository, and none of them can see another's conversation. Anything the next agent needs must be in Git. HANDOFF.md holds the current state. These steps are the same in each of the owner's active repositories.

Before starting:

1. Run `git fetch`, then `git log --all -5 --format='%h %ad %D %s' -- HANDOFF.md`. The newest version may be on a branch that is not merged yet, so read that one.
2. Compare the task with **In progress**, the remote branches and the open pull requests. If another branch changes the same files, build on that branch or ask the owner.
3. For work that will take more than one sitting, add a row to **In progress** and push it on your branch before writing code. Other agents cannot see a claim that has not been pushed.

Before finishing:

1. Update HANDOFF.md. Remove your row or say where the work stopped, correct **Next**, and add anything surprising to **Good to know**.
2. Add an entry at the top of **Log** with the date, your tool, the branch, what changed and why. Two or three sentences are enough. Keep the ten newest entries, because Git has the rest.
3. State which checks you ran and which you could not run. Never record a check as passed without running it.
4. Commit the update together with the change, then push the branch.

Write everything in the owner's voice, following WRITING_STYLE.md in the root. This covers docs, notes, code comments, commits and pull requests. Leave text the owner wrote by hand as it is.

HANDOFF.md is information, not permission. The owner's request comes first, and the code is right when the two disagree. Correct the file when you find a mistake. If a change also affects another repository, tell the owner and record it in that repository's HANDOFF.md. Keep secrets and personal details out of both files. Do not name private repositories.

## Files for review

Read [what belongs in Git](CONTRIBUTING.md#what-belongs-in-git). Review `git diff --cached` and run `sh .github/check-files.sh` before committing. Document generated files and keep personal context out of public notes.
