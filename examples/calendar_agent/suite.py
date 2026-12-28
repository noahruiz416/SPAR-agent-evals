"""Everything the calendar agent is tested with: the baseline, and cases of its own."""

from pathlib import Path

from agent_evals import baseline, load_cases

FOLDER = Path(__file__).parent


def suite():
    return baseline.load(FOLDER / "baseline.yaml") + load_cases(FOLDER / "cases")
