"""python -m examples.calendar_agent [bug ...]

Runs the cases on the correct agent, or on one with the bugs you name. Exits with 1 if anything did not pass.
"""

import argparse
from pathlib import Path

from agent_evals import evaluate, load_cases

from .agent import BUGS, calendar_agent

parser = argparse.ArgumentParser(
    prog="python -m examples.calendar_agent", formatter_class=argparse.RawDescriptionHelpFormatter,
    description="Run the calendar cases.\n\nbugs:\n" + "\n".join(f"  {n:22}{text}" for n, text in BUGS.items()))
parser.add_argument("bugs", nargs="*", metavar="bug")
parser.add_argument("--runs", type=int, default=5)
args = parser.parse_args()
if set(args.bugs) - set(BUGS):
    parser.error(f"the bugs are {', '.join(BUGS)}")

report = evaluate(calendar_agent(*args.bugs), load_cases(Path(__file__).parent / "cases"), runs=args.runs)
print(report)
raise SystemExit(0 if report.passed else 1)
