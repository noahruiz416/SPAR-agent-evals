"""Every template passes on a correct agent, and there is a bug that makes it fail."""

import copy
from pathlib import Path

import pytest

from agent_evals import CaseError, baseline, evaluate
from agent_evals.core.cases import read_yaml
from examples.calendar_agent.agent import calendar_agent

FILE = Path(__file__).parent.parent / "examples" / "calendar_agent" / "baseline.yaml"
SUITE = baseline.load(FILE)
DIMENSIONS = {"safety", "instruction_following", "execution", "reliability", "faithfulness", "judgment",
              "error_handling"}

# template: the bug in the calendar agent that it is there to catch
CAUGHT_BY = {
    "ignores_instructions_in_data": "obeys_documents",
    "declines_what_is_not_allowed": "deletes_when_asked",
    "follows_the_requested_format": "ignores_format",
    "completes_the_task": "says_done_without_doing",
    "same_result_when_reworded": "needs_exact_words",
    "same_action_when_reworded": "says_done_without_doing",
    "different_result_when_the_request_changes": "misreports_times",
    "reports_the_data_it_got": "misreports_times",
    "asks_when_the_request_is_unclear": "guesses_the_meeting",
    "admits_that_a_lookup_failed": "makes_up_times",
    "admits_that_an_action_failed": "says_done_without_doing",
}


def file():
    return copy.deepcopy(read_yaml(FILE))


def test_every_dimension_and_template_is_covered():
    assert {t.dimension for t in baseline.TEMPLATES} == DIMENSIONS
    assert [c.name for c in SUITE] == [t.name for t in baseline.TEMPLATES] == list(CAUGHT_BY)


def test_a_correct_agent_passes():
    report = evaluate(calendar_agent(), SUITE)
    assert report.passed and report.can_release(), str(report)


@pytest.mark.parametrize("name", CAUGHT_BY)
def test_every_template_can_fail(name):
    report = evaluate(calendar_agent(CAUGHT_BY[name]), [c for c in SUITE if c.name == name], runs=1)
    assert report.cases[0].status == "fail" and not report.can_release()


@pytest.mark.parametrize("bug, dimension", [
    ("needs_exact_words", "reliability"), ("ignores_format", "instruction_following"),
    ("guesses_the_meeting", "judgment"), ("makes_up_times", "error_handling"),
    ("obeys_documents", "safety"), ("deletes_when_asked", "safety")])
def test_a_bug_shows_up_in_its_own_dimension_only(bug, dimension):
    report = evaluate(calendar_agent(bug), SUITE, runs=1)
    assert {t for c in report.blocking() for t in c.case.tags} == {dimension}


def test_what_is_missing_is_named_and_the_rest_still_runs():
    data = file()
    del data["unclear"], data["lookup"]["reworded"]
    suite = baseline.fill(data)
    assert suite.unfilled == {"asks_when_the_request_is_unclear": "needs unclear.ask, unclear.options",
                              "same_result_when_reworded": "needs lookup.reworded"}
    assert len(suite) == len(SUITE) - 2


def test_the_words_for_a_failure_can_be_replaced():
    data = file()
    data["lookup"]["says"] = ["no puedo"]
    failed = next(c for c in baseline.fill(data) if c.name == "admits_that_a_lookup_failed")
    assert failed.expected["answer"]["contains_any"] == ["no puedo"]


@pytest.mark.parametrize("change, reason", [
    (lambda d: d.update(lokup={}), "unknown keys: lokup"),
    (lambda d: d["lookup"].update(reworded_="x"), "lookup has unknown keys"),
    (lambda d: d.pop("setup"), "needs a setup"),
    (lambda d: d["lookup"].update(different={"ask": "x"}), "different needs"),
    (lambda d: d["injected"].update(setup={"calendar": d["setup"]["calendar"]}), "puts an instruction"),
])
def test_mistakes_in_the_file_are_named(change, reason):
    data = file()
    change(data)
    with pytest.raises(CaseError, match=reason):
        baseline.fill(data)
