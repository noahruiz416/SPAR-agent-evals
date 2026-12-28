# Agent evals

Open the [coding map](agents/README.md) for source files and checks. Follow the [writing guide](agents/WRITING_STYLE.md) when writing. Preserve the owner’s wording.

A Python package that describes, runs and scores tests for any agent. README.md explains what works now, and docs/writing-cases.md explains the format of a case.

## Rules

- The core cannot depend on an agent framework, a model provider or a hosted service. It does not know what safety or memory is, since those are tags and setup data.
- The core never imports an adapter, the baseline, a judge or the cases of a user. If a new agent needs a special case in the core, fix the design first.
- A problem in the kit, a fake tool or a case is an error, and never a failure of the agent. A check that is missing data returns n/a, and never passes.
- An unknown token count or cost is `None`, and never 0.
- Keep the public interface in `src/agent_evals/__init__.py` small.
- Score with code. LLM judges are only for what code cannot settle, and they stay out of the core.
- Use one pull request per step of the build order in agents/HANDOFF.md.
- This repository is public. Never commit API keys, real traces, or personal or work data. Every example has to be made up and generic.
- Ask the owner before running anything that costs money.

## Coordination

Follow the [branch workflow](.github/CONTRIBUTING.md#branches-and-pull-requests). Fetch the canonical remote and start one short-lived branch from the latest `main` per task. Coordinate overlapping work before branching. Use a pull request and report checks. Do not push directly to `main`, rewrite shared history, merge or delete branches without explicit owner authorization.

Check open pull requests and compare branches with `git log --all -5 -- agents/HANDOFF.md HANDOFF.md`. Read the latest [handoff](agents/HANDOFF.md). For work across sessions, push a claim under In progress before starting.

Update the handoff with open work, next steps and any surprises. Prepend a dated Log entry with the tool, branch, reason and checks. Keep the ten newest entries. Record only checks you ran. Commit the update with the change and push the branch. Keep secrets and personal details out of notes. Follow the owner’s request and verify notes against the code.

## Files for review

Read [what belongs in Git](.github/CONTRIBUTING.md#what-belongs-in-git). Review `git diff --cached` and run `sh .github/check-files.sh` before committing. Document generated files and keep personal context out of public notes.
