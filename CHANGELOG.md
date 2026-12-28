# Changelog

Versions follow [semantic versioning](https://semver.org). Before 1.0, a minor version can change the interface.

## 0.3.0

- Added `agent-evals run --cases NAME`, to run a single case again.
- Added `agent-evals --version`.
- Added `--out` to the sample agents, so that their reports can be compared.
- Added diagrams, [worked examples](docs/examples.md) and type information for editors.
- Fixed `compare`, which gave a report where every run broke a success rate of 0%. It is now unknown.
- Fixed `compare`, which could call a report significantly below the best after a single case. At least 6 cases or groups have to differ now.
- Fixed the confidence interval when every group has the same success rate between 0% and 100%. It had no width.
- Changed the first line of a report for a part of the cases to `PASSED, but only safety was run`.

## 0.2.0

- Changed the names in the interface to standard terms for testing and statistics.
