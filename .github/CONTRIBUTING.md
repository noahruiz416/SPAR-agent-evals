# Contributing to Agent Evals

If you found a bug, describe how to reproduce it and add a test that fails without the fix. You need Python 3.10 or later, and the tests do not call a model.

```sh
python3 -m pip install -e ".[test]"
python3 -m pytest -q
```

A new check needs one case that passes and one that fails. If something is wrong with the kit, a mock tool or a case, the run has to be an error and never a failure of the agent.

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

Read `git diff --cached`, and run `sh .github/scripts/check-files.sh` from the root. It checks every staged file against the ignore rules, including files that were added with `git add -f`. If it finds a private file, `git restore --staged -- path/to/file` takes it out of the commit and keeps your copy.

To run this on each commit, use `git config --local core.hooksPath .github/hooks`. Read the hook first, and check that you do not already have a hooks path. If [Gitleaks](https://github.com/gitleaks/gitleaks) is installed, the hook also looks for credentials in the staged changes. `gitleaks git --redact --log-opts="--all"` checks the whole local history, and `sh .github/scripts/test-files.sh` tests the rules themselves.

CI runs the same checks, though only after the files are uploaded, and it cannot recognize every private record. If a credential reached Git, revoke it first and then follow [the security policy](SECURITY.md).
