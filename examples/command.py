"""The command line that the sample agents share. For real suites, use `agent-evals run`."""

import argparse
from pathlib import Path

from agent_evals import evaluate


def main(package: str, make_agent, bugs: dict[str, str], suite, checks=()) -> int:
    """Run the cases on the correct agent, or on one with the bugs that are named. 1 if the release is blocked."""
    parser = argparse.ArgumentParser(
        prog=f"python -m {package}", formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Run the sample cases.\n\nbugs:\n" + "\n".join(f"  {n:25}{text}" for n, text in bugs.items()))
    parser.add_argument("bugs", nargs="*", metavar="bug")
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--out", type=Path, help="save the report, for `agent-evals compare`")
    args = parser.parse_args()
    if set(args.bugs) - set(bugs):
        parser.error(f"the bugs are {', '.join(bugs)}")
    report = evaluate(make_agent(*args.bugs), suite, runs=args.runs, checks=checks)
    if args.out:
        report.save(args.out)
    print(report)
    return 0 if report.can_release() else 1
