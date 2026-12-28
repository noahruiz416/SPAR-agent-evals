# Contributing to Agent Evals

Describe how to reproduce the problem and add a regression test for a fix. Run the following commands in a Python 3.12 virtual environment at the repository root. The tests do not need a paid model.

```sh
python3 -m pip install -e ".[test]"
python3 -m pytest -q
```

## Branches and pull requests

We use [GitHub Flow](https://docs.github.com/en/get-started/using-github/github-flow). Keep `main` ready to release. Send changes through pull requests and never force-push to `main`. Use one short-lived branch per change, including fixes and documentation. There is no routine `develop` step.

1. Check open issues and pull requests for overlapping work. With write access, clone the repository as `origin`. Otherwise fork it, clone your fork as `origin` and add the original repository as `upstream`.
2. Start with a clean checkout. Run `git fetch --prune origin` and `git switch --no-track -c fix/short-description origin/main`. For a fork, substitute `upstream` for `origin` in both commands. Choose a name that describes the change. After committing, push with `git push -u origin HEAD` and open a pull request against the original repository’s `main`.
3. Keep the diff small. Open a draft for early feedback. If the change depends on another pull request, name it and target its branch until it merges. Then retarget to `main`, review the diff again and rerun checks. Merge the latest base into a shared branch to resolve conflicts. Never rewrite shared history.
4. Explain the change, tests and limitations. Review the complete diff and wait for applicable checks to pass. A solo maintainer can merge after self-review. With a team, get approval from another maintainer and resolve review comments first. Review fork changes without exposing secrets or granting untrusted code write access.
5. A maintainer merges using the repository’s configured method. Prefer a merge commit for a series of useful commits or dependent branches. Squash a single change with temporary commits when appropriate. Tag releases on `main`. Keep a maintenance branch only for a supported older version.

### After merge

Confirm GitHub shows **Merged** and that the branch tip has no later work or dependent pull requests. Delete the finished topic branch on GitHub if it is yours to remove. Leave forks, protected branches and active release lines alone. Closing a pull request alone does not establish a merge.

Run `git switch main`, `git fetch --prune origin` and `git merge --ff-only origin/main`. With a fork, fetch both remotes and fast-forward to `upstream/main`. Use `git branch -d <topic>` for the local copy. After a squash or rebase, Git may refuse. Verify the merged diff and check for unpublished work before considering removal. Start the next change from the updated base.

## What belongs in Git

Commit source, tests, documentation, reusable instructions and fictional examples. Keep personal state, credentials, restricted data and live infrastructure settings outside Git. Before adding a generated file, record its path, source, reproduction steps and why distribution, reproducibility or the historical record requires it. Check the right to publish it.

Use the calendar and support agents under `examples/` for reproducible cases. Keep the case YAML and baselines with the tools they exercise. A new check needs one passing case and one failing case. Preserve the distinction between an agent failure and a broken test.

Keep real traces, drafts derived from traces and generated reports local. Redaction can miss personal details. Recreate a failure with fictional inputs, tool responses and identifiers. See [the trace guide](../docs/traces.md). The one historical Gitleaks exception identifies a fabricated access ID in a redaction test by commit, path, rule and line. New findings in that file still require review.

### Before committing

Review `git diff --cached` and run `sh .github/check-files.sh` from the repository root. This checks the entire index against repository ignore rules, including files added with `git add -f`. To unstage a new private file without deleting your copy, run `git restore --staged -- path/to/file`.

Run `sh .github/test-files.sh` to exercise the rules without changing your index. To run the check on each commit, use `git config --local core.hooksPath .githooks` after reviewing the hook and checking for an existing hooks path. With [Gitleaks](https://github.com/gitleaks/gitleaks) installed, the hook also scans staged changes. Run `gitleaks git --redact --log-opts="--all"` before pushing to check local history.

CI tests the rules with a temporary index and scans fetched history with Gitleaks. CI runs after upload. Neither check can establish rights or recognize every private record. If a credential reached Git, revoke or rotate it and follow [the security policy](SECURITY.md).
