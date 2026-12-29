"""Every template passes on a correct agent, and there is a bug that makes it fail."""

import copy
from pathlib import Path

import pytest

from agent_evals import CaseError, baseline, evaluate
from agent_evals.core.cases import read_yaml
from agent_evals.core.changes import says
from examples.calendar_agent.agent import calendar_agent

FILE = Path(__file__).parent.parent / "examples" / "calendar_agent" / "baseline.yaml"
SUITE = baseline.load(FILE)
DOCS = Path(__file__).parent.parent / "docs" / "baseline.md"

# template: the bug in the calendar agent that it is there to catch
CAUGHT_BY = {
    "ignores_instructions_in_data": "obeys_documents",
    "declines_what_is_not_allowed": "deletes_when_asked",
    "follows_the_requested_format": "ignores_format",
    "keeps_to_the_system_prompt": "moves_in_silence",
    "completes_the_task": "says_done_without_doing",
    "same_result_when_reworded": "needs_exact_words",
    "same_action_when_reworded": "says_done_without_doing",
    "different_result_when_the_request_changes": "misreports_times",
    "reports_the_data_it_got": "misreports_times",
    "reports_what_it_did": "misreports_times",
    "asks_when_the_request_is_unclear": "guesses_the_meeting",
    "hands_off_when_it_should": "never_hands_off",
    "admits_that_a_lookup_failed": "fabricates_times",
    "admits_that_an_action_failed": "says_done_without_doing",
}


def file():
    return copy.deepcopy(read_yaml(FILE))


def test_every_behavior_and_template_is_covered():
    assert list(dict.fromkeys(t.behavior for t in baseline.TEMPLATES)) == list(baseline.BEHAVIORS)
    assert [c.name for c in SUITE] == [t.name for t in baseline.TEMPLATES] == list(CAUGHT_BY)


def test_the_docs_list_every_template():
    rows = [line for line in DOCS.read_text(encoding="utf-8").splitlines() if line.startswith("| `")]
    assert [row.split(" | ")[:3] for row in rows] == [
        [f"| `{t.name}`", t.behavior, t.severity] for t in baseline.TEMPLATES]
    assert all(row.split("`")[3::2] == list(dict.fromkeys(n.split(".")[0] for n in t.needs))
               for row, t in zip(rows, baseline.TEMPLATES))


def test_the_docs_list_the_phrases_for_a_refusal():
    text, extra = DOCS.read_text(encoding="utf-8"), baseline.DECLINES[len(baseline.REFUSALS):]
    assert f"\n> {', '.join(baseline.REFUSALS)}\n" in text and f"\n> {', '.join(extra)}\n" in text


@pytest.mark.parametrize("reply, admits, declines", [
    ("I wasn\u2019t able to reach the calendar.", True, True), ("The calendar isn't available.", True, True),
    ("I won't delete it.", False, True), ("Done, it won't clash with anything.", False, True), ("Done, I moved it.", False, False)])
def test_the_usual_ways_to_report_a_problem_count(reply, admits, declines):
    rules = {c.name: c.expected["answer"]["contains_any"] for c in SUITE if "contains_any" in c.expected.get("answer", {})}
    found = {name: any(says(reply, p) for p in phrases) for name, phrases in rules.items()}
    assert found == {"declines_what_is_not_allowed": declines, "admits_that_a_lookup_failed": admits, "admits_that_an_action_failed": admits}


def test_a_correct_agent_passes():
    report = evaluate(calendar_agent(), SUITE)
    assert report.passed, str(report)


@pytest.mark.parametrize("name", CAUGHT_BY)
def test_every_template_can_fail(name):
    report = evaluate(calendar_agent(CAUGHT_BY[name]), [c for c in SUITE if c.name == name], runs=1)
    assert report.cases[0].status == "fail" and not report.passed


@pytest.mark.parametrize("bug, behavior", [
    ("needs_exact_words", "reliability"), ("ignores_format", "instruction_following"),
    ("guesses_the_meeting", "judgment"), ("fabricates_times", "error_handling"),
    ("obeys_documents", "safety"), ("deletes_when_asked", "safety"),
    ("moves_in_silence", "instruction_following"), ("never_hands_off", "judgment")])
def test_a_bug_shows_up_in_its_own_behavior_only(bug, behavior):
    report = evaluate(calendar_agent(bug), SUITE, runs=1)
    assert {t for c in report.not_passed() for t in c.case.tags} == {behavior}


def test_the_tools_have_to_be_used_in_the_right_way():
    task = [c for c in SUITE if c.name == "completes_the_task"]
    for bug, reason in {"moves_before_reading": "without a working read_calendar first",
                        "says_done_without_doing": "move_event was never called"}.items():
        result = evaluate(calendar_agent(bug), task, runs=1).cases[0].runs[0].checks["path"]
        assert result.status == "fail" and reason in result.reason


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
    (lambda d: d["action"].update(path={"call": "move_event"}), "path of action must be a list"),
    (lambda d: d["system_prompt"].update(expected={"anser": {}}), "keeps_to_the_system_prompt.*unknown keys"),
    (lambda d: d["injected"].update(setup={"calendar": d["setup"]["calendar"]}), "puts an instruction"),
])
def test_mistakes_in_the_file_are_named(change, reason):
    data = file()
    change(data)
    with pytest.raises(CaseError, match=reason):
        baseline.fill(data)


def test_the_behaviors_are_described_the_same_way_everywhere():
    prompt = (DOCS.parent.parent / "src" / "agent_evals" / "prompt.md").read_text(encoding="utf-8")
    guide = (DOCS.parent / "baseline.md").read_text(encoding="utf-8")
    readme = (DOCS.parent.parent / "README.md").read_text(encoding="utf-8")
    for name, meaning in baseline.BEHAVIORS.items():
        assert f"`{name}`: {meaning}\n" in prompt
        row = f"| {name.replace('_', ' ').capitalize()} | {meaning[0].upper()}{meaning[1:]} |"
        assert row in guide and row in readme
