# Contributing to SPAR

If you found a bug, describe how to reproduce it. Add a test that fails without the fix. You must have Python 3.10 or later. The tests do not call a model, so they are free to run.

```sh
python3 -m pip install -e ".[test,lint]"
python3 -m pytest -q
ruff check .
mypy
```

A new check must have one case that passes and one case that fails. If there is a problem in the package, a mock tool or a case, the run must be an error. It must never be a failure of the agent. The [design notes](../docs/design.md) explain the decisions that you can easily undo by accident.

## How the Code Fits Together

![In a test, cases.py reads the YAML and runner.py runs your agent with the mock tools in environment.py. For traces, sources reads them and redaction.py hides private data. Both end in a Run, and checks.py, report.py and compare.py work on that](../docs/images/code-map.svg)

A test and a trace both make the same record, which has the name `Run`. The checks, reports and comparisons use only this record. To add a different tracing tool, you only write a new file in `sources/` that makes `Run` objects.

`agent-evals validate` also makes a `Run` for each example in a case. `core/examples.py` puts a script in place of the agent, and the rest is the same code as in a test.

## Documentation

Write short, plain sentences in a natural voice, with ASD-STE100 Simplified Technical English as a guide. The [instructions for coding agents](../AGENTS.md#writing) list the rules.

`tests/test_docs.py` checks the links. It also runs the quick start of the README and the examples in [Getting Started](../docs/getting-started.md) and [Writing Cases with a Coding Agent](../docs/coding-agents.md), and compares the output with the text in the docs. If you change the output of a command, update the docs in the same pull request.

`tests/test_agent_tooling.py` checks what a coding agent gets. The prompt and the schema must have every field that the loader accepts, and the case in the prompt must work.

## Pull Requests

1. Look for open issues and pull requests on the same subject. If you do not have write access, fork the repository.
2. Start one branch for each change from the latest `main`. Give the branch a name that describes the change.
3. Keep the change small. If it depends on another pull request, name that pull request.
4. Explain the change, the tests that you ran and the work that is still open.
5. Wait for the checks to pass before you merge.
6. Delete the branch after the merge.

Do not push to `main`. Do not rewrite shared history.

## What Belongs in Git

Commit code, tests, docs and synthetic examples. Keep these files on your machine:

- Real traces, and drafts from real traces
- Saved reports
- Credentials and personal files

The rules that remove private data from traces do not find everything. Write the failure again with fictional names and data. [Using Traces](../docs/traces.md#private-data) lists the data that the rules find.

If you add a generated file, explain it in the pull request. Say where it came from, how to make it again and why it must be in the repository. Make sure that you have permission to publish it.

The files in `tests/data/` are generated. They contain the spans of a LangChain agent and a Google ADK agent, with a scripted model and fictional data. We sent the spans to a local Phoenix and read them back with `client.spans.get_spans()`. We kept only the attributes that the package reads. These files are necessary because every framework records data in its own way, and spans that you write by hand do not show this.

`.gitleaksignore` has two exceptions for Gitleaks. Both are for the same synthetic access ID in old versions of a redaction test. Review everything that is new in this file.

### Before Committing

1. Read `git diff --cached`.
2. Run `sh .github/scripts/check-files.sh` from the root. It looks for private files in the staged files.
3. If you must remove a file from the commit, use `git restore --staged -- path/to/file`. This keeps your copy.

To run this check on each commit, use `git config --local core.hooksPath .github/hooks`. If you installed [Gitleaks](https://github.com/gitleaks/gitleaks), the hook also looks for credentials.

CI runs the same checks, but only after you upload the files. If you pushed a credential, revoke it first. Then follow [the security policy](SECURITY.md).
