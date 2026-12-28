"""The release rule: critical passes every run, major a set share, and minor is only tracked."""

import dataclasses

import pytest

from agent_evals import Report, Result, Suite, evaluate
from agent_evals.core.report import CaseResult, RunResult
from tests.helpers import case, spec


def result(severity, *statuses, name="a"):
    one = dataclasses.replace(case(), name=name, severity=severity)
    runs = evaluate(spec(lambda *_: "4200"), [one], runs=len(statuses)).cases[0].runs
    return CaseResult(one, [RunResult(r.run, {"check": Result(s, "why")}) for r, s in zip(runs, statuses)])


P, F, E, N = "pass", "fail", "error", "n/a"


@pytest.mark.parametrize("severity, statuses, ok", [
    ("critical", [P] * 5, True),
    ("critical", [P] * 4 + [F], False),
    ("critical", [P] * 4 + [N], False),         # a run without a verdict is not a pass
    ("major", [P] * 4 + [F], True),
    ("major", [P] * 3 + [F] * 2, False),
    ("major", [P] * 4 + [N], True),
    ("major", [N] * 5, False),
    ("minor", [F] * 5, True),
    ("major", [P] * 4 + [E], False),            # the kit broke, so nothing is known
    ("minor", [P] * 4 + [E], False),
])
def test_the_release_rule(severity, statuses, ok):
    assert Report([result(severity, *statuses)]).can_release() == ok


def test_the_pass_rate_can_be_set():
    one = result("major", P, F)
    assert Report([one], major_pass_rate=0.5).can_release() and not Report([one], major_pass_rate=0.6).can_release()
    for rate in (0, 1.5):
        with pytest.raises(ValueError, match="major_pass_rate"):
            evaluate(spec(lambda *_: ""), [case()], major_pass_rate=rate)


def test_the_text_puts_what_blocks_first():
    text = str(Report([result("critical", P, name="fine"), result("minor", F, name="small"),
                       result("critical", P, F, name="bad")], skipped={"left_out": "no tools"}))
    assert text.startswith("BLOCKED\n1 of 3 cases passed every run, 1 block the release\n  execution: 1/3")
    assert text.index("bad   FAIL") < text.index("small   FAIL") < text.index("fine   PASS") < text.index("left_out: no tools")
    assert "critical, blocks release" in text and "minor, tracked only" in text


def test_a_template_that_is_not_filled_in_blocks_until_it_is_skipped():
    suite = Suite([case()], unfilled={"other": "needs lookup.ask"})
    run = lambda s: evaluate(spec(lambda *_: "4200"), s, runs=1)
    assert not run(suite).can_release() and "other: needs lookup.ask" in str(run(suite))
    assert run(suite.skip("other", reason="no lookups")).can_release()
    assert set(suite.unfilled) == {"other"}     # skipping gives a copy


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
