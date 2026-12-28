"""What a report says about its runs."""

import dataclasses
import json

import pytest

from agent_evals import Report, Result, Suite, evaluate
from agent_evals.core.report import CaseResult, RunResult
from tests.helpers import case, spec


def result(severity, *statuses, name="a"):
    one = dataclasses.replace(case(), name=name, severity=severity)
    runs = evaluate(spec(lambda *_: "4200"), [one], runs=len(statuses)).cases[0].runs
    return CaseResult(one, [RunResult(r.run, {"check": Result(s, "why")}) for r, s in zip(runs, statuses)])


P, F, E, N = "pass", "fail", "error", "n/a"


@pytest.mark.parametrize("statuses, status, passed", [
    ([P] * 5, "pass", True), ([P] * 4 + [F], "fail", False), ([P] * 4 + [N], "n/a", False), ([P] * 4 + [E], "error", False),
    ([F, E], "fail", False)])
def test_a_case_passes_if_every_run_did(statuses, status, passed):
    report = Report([result("minor", *statuses)])
    assert report.cases[0].status == status and report.passed == passed


def test_the_text_puts_the_worst_first():
    text = str(Report([result("critical", P, name="fine"), result("minor", F, name="small"),
                       result("critical", P, F, name="bad")], skipped={"left_out": "no tools"}))
    assert text.startswith("1 of 3 cases passed\n  execution: 1/3")
    assert text.index("bad   FAIL   1/2 runs passed   critical") < text.index("small   FAIL") < text.index("fine   PASS")
    assert text.index("fine   PASS") < text.index("left_out: no tools")


def test_a_baseline_scenario_that_is_not_set_up_is_listed_and_changes_nothing():
    suite = Suite([case()], unfilled={"other": "needs lookup.ask"})
    run = lambda s: evaluate(spec(lambda *_: "4200"), s, runs=1)
    assert run(suite).passed and "other: needs lookup.ask" in str(run(suite))
    assert "needs lookup.ask" not in str(run(suite.skip("other", reason="no lookups")))
    assert set(suite.unfilled) == {"other"}     # skipping gives a copy


def test_a_report_from_an_older_version_can_be_read():
    report = Report([result("major", P)])
    old = json.loads(report.to_json()) | {"major_pass_rate": 0.8}
    assert Report.from_json(json.dumps(old)) == report


def test_skipping_takes_a_reason_and_a_real_name():
    suite = Suite([case()])
    assert len(suite.skip("sales", reason="not needed")) == 0
    with pytest.raises(ValueError, match="needs a reason"):
        suite.skip("sales", reason=" ")
    with pytest.raises(ValueError, match="no case called"):
        suite.skip("sale", reason="x")


def test_a_case_cannot_be_replaced_by_one_with_the_same_name():
    with pytest.raises(ValueError, match="same name"):
        evaluate(spec(lambda *_: ""), Suite([case()]) + [dataclasses.replace(case(), severity="minor")])


def test_the_report_says_what_the_agent_said():
    changed = case(expected={"changed": {"notes": [{"text": "x"}]}})
    text = str(evaluate(spec(lambda *_: "I saved it."), [changed], runs=2))
    assert text.count("The agent said: 'I saved it.'") == 1
