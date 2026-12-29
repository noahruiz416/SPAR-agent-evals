"""Reports can be saved, and two of them can be put side by side."""

import dataclasses

import pytest

from agent_evals import KitError, Report, Result, Suite, compare, evaluate
from tests.helpers import case, spec


def suite(count=20, **changes):
    return Suite([dataclasses.replace(case(), name=f"c{i}", tags=["execution", f"half:{i % 2}", f"world:{i // 2}"], **changes)
                  for i in range(count)])


def report(wins, cost=0.1, runs=2, cases=None, **options):
    """An agent that gets the first cases right."""
    turn = iter(range(10_000))
    cases = cases or suite()

    def act(tools, message, env):
        env.model_call("a", "m", tokens_in=10, tokens_out=1, cost=cost)
        return "4200" if next(turn) % len(cases) < wins else "no"

    return evaluate(spec(act, versions={"model": f"m{wins}"}), cases, runs=runs, **options)


def notes(*reports, **options):
    return [s.note for s in compare(reports, **options).summaries]


def test_a_report_survives_saving(tmp_path):
    one = report(3, cases=suite(4).fixed("v1"))
    one.save(tmp_path / "new" / "a.json")
    again = Report.load(tmp_path / "new" / "a.json")
    assert again == one and str(again) == str(one)
    for text, reason in (('{"a": 1}', "it has no schema version"), ("name: a", "it is not JSON"), ("[]", "it has no schema version"),
                         ('{"schema_version": "9"}', "schema version 9 is not supported")):
        (tmp_path / "b.json").write_text(text)
        with pytest.raises(ValueError, match=rf"b.json cannot be read as a saved report: {reason}"):
            Report.load(tmp_path / "b.json")


def test_the_numbers():
    s = compare([report(10), report(20)]).summaries[0]
    assert (s.runs, s.success, s.pass_k, s.tokens_in, s.tokens_out) == (40, 0.5, 0.5, 400, 40)
    assert s.cost == pytest.approx(4) and s.cost_per_success == pytest.approx(0.2)
    assert s.seconds is not None and 0.2 < s.low < 0.5 < s.high < 0.8


def test_an_unknown_cost_is_not_free():
    s = compare([report(10, cost=None), report(10)]).summaries[0]
    assert s.cost is None and s.cost_per_success is None and s.tokens_in == 400


def test_ranks_and_ties():
    assert notes(report(18), report(17), report(9), report(3), minimum=0.4) == [
        "highest success rate, cheapest per success", "not distinguishable from the best", "significantly below the best", "not ranked: below the minimum"]
    assert notes(report(18), report(17, cost=0.01))[1] == "not distinguishable from the best, cheapest per success"
    assert notes(report(20), report(20))[1] == "tied for the highest success rate"


def test_a_clean_sweep_is_not_certainty():
    s = compare([report(20), report(20)]).summaries[0]
    assert 0.8 < s.low < 1 and s.high == 1


def test_cases_that_belong_together_count_once():
    alone, grouped = (compare([report(20)] * 2, group=g).summaries[0] for g in (None, "world"))
    assert len(alone.groups) == 20 and len(grouped.groups) == 10 and grouped.low < alone.low


def test_tables_by_tag():
    tables = compare([report(1), report(20)], group="world").tables
    assert tables == {"tag": {"execution": [0.05, 1.0]}, "half": {"0": [0.1, 1.0], "1": [0.0, 1.0]}}


def test_what_broke_and_what_got_fixed():
    text = str(compare([report(2, cases=suite(3)), report(3, cases=suite(3))], ["old", "new"]))
    assert "new against old\n\nFixed:\n  c2: 0/2 runs passed before, 2/2 runs passed now" in text and "Broke" not in text
    assert "Versions:\n  model: m2 before, m3 now" in text
    assert "Broke:\n  c2" in str(compare([report(3, cases=suite(3)), report(2, cases=suite(3))]))


def test_an_edited_case_is_not_compared():
    text = str(compare([report(0, cases=suite(3)), report(3, cases=suite(3, severity="minor"))]))
    assert "Edited, so not compared:\n  c0\n  c1\n  c2" in text and "Fixed" not in text


def test_fixed_versions_do_not_mix():
    v1 = report(3, cases=suite(3).fixed("v1"))
    compare([v1, v1])
    for other in (suite(3).fixed("v2"), suite(3), suite(4).fixed("v1"), suite(3, severity="minor").fixed("v1")):
        with pytest.raises(ValueError, match="cannot be compared"):
            compare([v1, report(3, cases=other)])
    with pytest.raises(ValueError, match="cannot be compared"):
        compare([v1, report(3, runs=1, cases=suite(3).fixed("v1"))])


def test_a_changed_suite_has_no_version():
    fixed = suite(3).fixed("v1")
    assert [s.version for s in (fixed, fixed + [case()], fixed.skip("c0", reason="x"), fixed.only(["half:0"]))] == [
        "v1", None, None, None]


def test_a_cost_limit_stops_the_run_and_keeps_what_was_paid_for():
    one = report(4, cost=1.0, runs=3, cases=suite(4), max_cost=5)
    assert [len(c.runs) for c in one.cases] == [2, 1, 1, 1]         # spread over the cases, not all on the first
    assert not one.passed and "Incomplete: the cost limit of $5 was reached" in str(one)
    assert "not ranked: cut short" in notes(one, report(4, cases=suite(4)))[0]


def test_an_unknown_cost_stops_a_run_with_a_limit():
    one = report(4, cost=None, cases=suite(4), max_cost=5)
    assert sum(len(c.runs) for c in one.cases) == 1 and "did not report its cost" in one.stopped


def test_a_limit_that_is_reached_on_the_last_run_changes_nothing():
    assert report(4, cost=1.0, runs=1, cases=suite(4), max_cost=4).passed


@pytest.mark.parametrize("cost", [-1, float("nan"), "1", True])
def test_a_cost_that_is_not_an_amount_is_a_problem_in_the_adapter(cost):
    assert report(1, cost=cost, runs=1, cases=suite(1)).kit_broke()


def test_stopping_by_hand_keeps_the_runs_so_far():
    def stop(case, result):
        if case.name == "c1":
            raise KeyboardInterrupt

    one = report(4, runs=1, cases=suite(4), on_run=stop)
    assert [len(c.runs) for c in one.cases] == [1, 1, 0, 0] and not one.passed and "by hand" in str(one)


def test_runs_at_the_same_time_give_the_same_report():
    import threading
    both = threading.Barrier(4, timeout=5)      # only passes if four runs are really going at once

    def act(tools, message, env):
        both.wait()
        return "4200"

    one = evaluate(spec(act), suite(4), runs=2, parallel=4)
    assert one.passed and [[r.run.attempt for r in c.runs] for c in one.cases] == [[1, 2]] * 4


def test_a_report_where_every_run_broke_has_no_success_rate():
    broken = report(1, runs=1, cases=suite(1))
    for found in broken.cases:
        for run in found.runs:
            run.checks = {"kit": Result("error", "the model was down")}
    table = compare([broken], ["broken"]).table()
    assert "| broken | unknown      | unknown | unknown |" in table and "below the minimum" not in table


def test_a_few_cases_are_not_enough_for_a_significant_difference():
    def small(wins, count):
        return report(wins, cases=suite(count))
    assert notes(small(5, 5), small(0, 5))[1].startswith("not distinguishable")
    assert notes(small(6, 6), small(0, 6))[1].startswith("significantly below")


def test_the_interval_has_a_width_when_every_group_is_the_same():
    s = compare([report(10), report(10)], group="half").summaries[0]
    assert set(s.groups.values()) == {0.5} and s.low < 0.5 < s.high


def test_a_broken_test_is_not_blamed_on_the_agent():
    def broken(tools, message, env):
        raise KitError("the provider is down")

    good, bad = (evaluate(spec(act), [case()], runs=1) for act in (lambda *_: "4200", broken))
    for pair in ((good, bad), (bad, good)):
        text = compare(pair).changes[0]
        assert "The test broke, so not compared:\n  sales" in text and "Broke:" not in text and "Fixed:" not in text


def test_a_failure_is_not_hidden_by_a_run_that_broke():
    turn = iter(range(10))

    def act(tools, message, env):
        if next(turn) == 0:
            raise KitError("the provider is down")
        return "no"

    good, bad = evaluate(spec(lambda *_: "4200"), [case()], runs=3), evaluate(spec(act), [case()], runs=3)
    assert "Broke:\n  sales" in compare([good, bad]).changes[0]
