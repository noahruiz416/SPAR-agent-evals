# Contributing to Agent Evals

If you found a bug, describe how to reproduce it and add a test that fails without the fix. You need Python 3.10 or later, and the tests do not call a model.

```sh
python3 -m pip install -e ".[test]"
python3 -m pytest -q
```

A new check needs one case that passes and one that fails. If something is wrong with the kit, a mock tool or a case, the run has to be an error and never a failure of the agent. [The design notes](../docs/design.md) explain the decisions that are easy to undo by accident.

## How the code fits together

![Two tracks that join. In a test, cases.py reads the YAML and runner.py runs your agent with the mock tools in environment.py. For traces, sources reads them and redaction.py hides private data. Both end in a Run, and checks.py, report.py and compare.py work on that](../docs/images/code-map.svg)

A test and a trace end in the same record, called `Run`. Checks, reports and comparisons only ever see that record. To read traces from another tool, add a file to `sources/` that makes `Run` objects, and leave the rest alone.

## Pull requests

1. Look for open issues and pull requests on the same subject. If you do not have write access, fork the repository.
2. Start one branch per change from the latest `main`, with a name that describes the change.
3. Keep the change small. If it depends on another pull request, name it.
4. Explain what changed, which tests you ran and what is still open. Wait for the checks to pass before merging.

Do not push to `main` or rewrite shared history. Delete the branch after it is merged.

## What belongs in Git

Commit code, tests, docs and synthetic examples. Real traces, drafts made from them, saved reports, credentials and personal files stay on your machine. The rules that remove private data from traces can miss something, so recreate a failure with fictional names and data. [Using traces](../docs/traces.md) explains this.

If you add a generated file, say in the pull request where it came from, how to make it again and why it has to be in the repository. Check that you are allowed to publish it.

The files in `tests/data/` are generated. They are the spans of a LangChain and a Google ADK agent with a scripted model and fictional data, sent to a local Phoenix and read back with `client.spans.get_spans()`. Only the attributes that the kit reads were kept. They are there because every framework logs in its own way, and made-up spans would not show that.

There is one exception for Gitleaks in `.gitleaksignore`. It covers a synthetic access ID in a redaction test, and anything new in that file still has to be reviewed.

### Before committing

Read `git diff --cached`, and run `sh .github/scripts/check-files.sh` from the root. It looks for private files among the staged ones. `git restore --staged -- path/to/file` takes one out of the commit and keeps your copy.

To run this on each commit, use `git config --local core.hooksPath .github/hooks`. If [Gitleaks](https://github.com/gitleaks/gitleaks) is installed, the hook also looks for credentials.

CI runs the same checks, but only after the files are uploaded. If a credential reached Git, revoke it first and then follow [the security policy](SECURITY.md).
