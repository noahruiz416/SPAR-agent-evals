# Contributing to agent-evals

If you found a bug, describe how to reproduce it and add a test that fails without the fix. You need Python 3.10 or later. The tests do not call a model, so they are free to run.

```sh
python3 -m pip install -e ".[test,lint]"
python3 -m pytest -q
ruff check .
mypy
```

A new check needs one case that passes and one that fails. If something is wrong with the package, a mock tool or a case, the run has to be an error and never a failure of the agent. The [design notes](../docs/design.md) explain the decisions that are easy to undo by accident.

## How the Code Fits Together

![In a test, cases.py reads the YAML and runner.py runs your agent with the mock tools in environment.py. For traces, sources reads them and redaction.py hides private data. Both end in a Run, and checks.py, report.py and compare.py work on that](../docs/images/code-map.svg)

A test and a trace both end in the same record, which is called `Run`. The checks, reports and comparisons only use this record, so support for another tracing tool only needs a new file in `sources/` that creates `Run` objects.

## Documentation

Write plain, full sentences and give the reason for a rule. Avoid slogans, clever headings and contractions. `tests/test_docs.py` checks the links, and it also runs the main example of the README and compares the output with what the README shows. If you change the output of a command, update the docs in the same pull request.

## Pull Requests

1. Look for open issues and pull requests on the same subject. If you do not have write access, fork the repository.
2. Start one branch for each change from the latest `main`, with a name that describes the change.
3. Keep the change small. If it depends on another pull request, name it.
4. Explain what changed, which tests you ran and what is still open. Wait for the checks to pass before merging.

Do not push to `main` or rewrite shared history. Delete the branch after it is merged.

## What Belongs in Git

Commit code, tests, docs and synthetic examples. Real traces, drafts made from them, saved reports, credentials and personal files stay on your machine. The rules that remove private data from traces can miss something, so recreate a failure with fictional names and data. [Using Traces](../docs/traces.md#private-data) lists what they cover.

If you add a generated file, say in the pull request where it came from, how to create it again and why it has to be in the repository. Check that you are allowed to publish it.

The files in `tests/data/` are generated. They contain the spans of a LangChain and a Google ADK agent with a scripted model and fictional data, which were sent to a local Phoenix and read back with `client.spans.get_spans()`. Only the attributes that the package reads were kept. These files are needed because every framework logs in its own way, and spans written by hand would not show that.

There are two exceptions for Gitleaks in `.gitleaksignore`. Both cover the same synthetic access ID in old versions of a redaction test. Anything new in that file has to be reviewed.

### Before Committing

Read `git diff --cached`, and run `sh .github/scripts/check-files.sh` from the root. It looks for private files among the staged ones. `git restore --staged -- path/to/file` takes a file out of the commit and keeps your copy.

To run this check on each commit, use `git config --local core.hooksPath .github/hooks`. If [Gitleaks](https://github.com/gitleaks/gitleaks) is installed, the hook also looks for credentials.

CI runs the same checks, but only after the files are uploaded. If a credential was pushed, revoke it first and then follow [the security policy](SECURITY.md).
