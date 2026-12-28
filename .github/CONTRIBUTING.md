# Contributing to Agent Evals

Use a branch for one change. Describe how to reproduce the problem and add a regression test for a fix. Run the following commands in a Python 3.12 virtual environment at the repository root. The tests do not need a paid model.

```sh
python3 -m pip install -e ".[test]"
python3 -m pytest -q
```

## What belongs in Git

Commit source, tests, documentation, reusable instructions and fictional examples. Keep personal state, credentials, restricted data and live infrastructure settings outside Git. Before adding a generated file, record its path, source, reproduction steps and why distribution, reproducibility or the historical record requires it. Check the right to publish it.

Use the calendar and support agents under `examples/` for reproducible cases. Keep the case YAML and baselines with the tools they exercise. A new check needs one passing case and one failing case. Preserve the distinction between an agent failure and a broken test.

Keep real traces, drafts derived from traces and generated reports local. Redaction can miss personal details. Recreate a failure with fictional inputs, tool responses and identifiers. See [the trace guide](../docs/traces.md). The one historical Gitleaks exception identifies a fabricated access ID in a redaction test by commit, path, rule and line. New findings in that file still require review.

### Before committing

Review `git diff --cached` and run `sh .github/check-files.sh` from the repository root. This checks the entire index against repository ignore rules, including files added with `git add -f`. To unstage a new private file without deleting your copy, run `git restore --staged -- path/to/file`.

Run `sh .github/test-files.sh` to exercise the rules without changing your index. To run the check on each commit, use `git config --local core.hooksPath .githooks` after reviewing the hook and checking for an existing hooks path. With [Gitleaks](https://github.com/gitleaks/gitleaks) installed, the hook also scans staged changes. Run `gitleaks git --redact --log-opts="--all"` before pushing to check local history.

CI tests the rules with a temporary index and scans fetched history with Gitleaks. CI runs after upload. Neither check can establish rights or recognize every private record. If a credential reached Git, revoke or rotate it and follow [the security policy](SECURITY.md).
