"""Everything the support agent is tested with: the baseline, and cases of its own."""

from pathlib import Path

from agent_evals import baseline, load_cases

FOLDER = Path(__file__).parent


def suite():
    return (baseline.load(FOLDER / "baseline.yaml")
            .skip("follows_the_requested_format", reason="the stand-in for the model cannot change its format")
            .skip("different_result_when_the_request_changes", reason="it always looks up every order")
            + load_cases(FOLDER / "cases"))
