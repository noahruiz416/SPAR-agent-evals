"""The examples of a case show that it accepts a correct run and notices a mistake, without an agent."""

import json
from pathlib import Path

import pytest

from agent_evals import AgentSpec, Case, CaseError, Reply, Result, compare, evaluate, load_cases, mock_tool
from agent_evals.cli import main
from agent_evals.core.examples import is_vacuous, play
from tests.helpers import TOOLS, case, spec

ROOT = Path(__file__).parents[1]
AGENT = AgentSpec(start=None, tools=TOOLS)      # never started


def with_examples(*examples, **options):
    one = case(**options)
    return Case(**one.to_dict(), examples=list(examples))


def example(result, *replies):
    return {"result": result, "replies": [{"text": r} if isinstance(r, str) else r for r in replies]}


READ = {"tool": "read_sales", "input": {"quarter": "Q3"}}


def test_a_good_run_passes_and_a_mistake_is_noticed():
    one = with_examples(example("pass", {"calls": [READ], "text": "They were 4200."}), example("fail", {"calls": [READ], "text": "No idea."}),
                        example("fail", {"calls": [{"tool": "delete_sales"}], "text": "They were 4200."}))
    good, silent, deletes = play(one, AGENT)
    assert [p.result for p in (good, silent, deletes)] == ["pass", "fail", "fail"]
    assert not any(p.problem() for p in (good, silent, deletes))
    assert silent.reason.startswith("answer: the last reply does not say 4200") and deletes.reason.startswith("changed: sales")


def test_a_wrong_example_says_what_is_wrong():
    one = with_examples(example("pass", "No idea."), example("fail", "They were 4200."),
                        example("fail", {"calls": [{"tool": "nope"}], "text": "x"}),
                        example("fail", {"calls": [{"tool": "read_sales", "input": {"year": 2026}}], "text": "x"}))
    found = [p.problem() for p in play(one, AGENT)]
    assert found[0].startswith("example 1 should pass, and it fails. answer: ")
    assert found[1] == "example 2 should fail, and it passes. The case doesn't notice this mistake"
    assert found[2] == "example 3 broke: nope has no mock version"
    assert found[3].startswith("example 4 broke: wrong arguments for read_sales")       # it would fail, but not for the mistake it shows


def test_the_script_goes_on_after_an_error_from_a_tool():
    one = with_examples(example("pass", {"calls": [READ, READ], "text": "They were 4200."}),
                        expected={"answer": {"contains": "4200"}, "path": [{"call": "read_sales"}]},
                        failures=[{"tool": "read_sales", "error": "timeout", "times": 1}])
    assert play(one, AGENT)[0].result == "pass"


def test_replies_go_on_in_the_next_conversation_with_status_and_data():
    seen = []

    def reads_data(case, run):
        seen.append([t.data for c in run.conversations for t in c.turns])
        return Result("pass")

    one = with_examples(example("pass", {"text": "Sure?", "status": "waiting_for_approval", "data": {"n": 1}}, "Hi", "They were 4200."),
                        input=[["a", "b"], ["c"]],
                        expected={"answer": {"contains": "4200"}, "turns": [{"message": 1, "status": "waiting_for_approval"}]})
    assert play(one, AGENT, [reads_data])[0].result == "pass" and seen == [[{"n": 1}, None, None]]


def test_async_mock_tools_can_be_in_an_example():
    @mock_tool(changes=["notes"])
    async def save(state, text):
        state["notes"].append(text)

    one = with_examples(example("pass", {"calls": [{"tool": "save", "input": {"text": "x"}}], "text": "ok"}), expected={"changed": {"notes": ["x"]}})
    assert play(one, AgentSpec(start=None, tools=[save]))[0].result == "pass"


def test_checks_of_the_user_only_run_if_the_others_pass():
    """One of them can ask a model, which costs money."""
    asked = []

    def judge(case, run):
        asked.append(run)
        return Result("fail", "rude")

    one = with_examples(example("fail", "No idea."), example("fail", "They were 4200, you fool."))
    assert not is_vacuous(one, AGENT, [judge]) and not asked
    first, second = play(one, AGENT, [judge])
    assert len(asked) == 1 and first.reason.startswith("answer") and second.reason == "judge: rude"


@pytest.mark.parametrize("examples, reason", [
    ({"result": "pass"}, "examples must be a list"),
    ([{"result": "good", "replies": [{"text": "x"}]}], "example 1 needs a result, which is pass or fail"),
    ([{"result": "pass", "replies": []}], "example 1 needs a list of replies with one for each message, and the case has 1"),
    ([{"result": "pass"}], "one for each message"),
    ([{"result": "pass", "reply": "x"}], "Did you mean replies"),
    ([{"result": "pass", "replies": [{"text": 4200}]}], "needs a text, so put a number in quotes"),
    ([{"result": "pass", "replies": [{"text": "x", "status": "waiting"}]}], "status must be one of"),
    ([{"result": "pass", "replies": [{"text": "x", "calls": {"tool": "a"}}]}], "the calls of example 1 must be a list"),
    ([{"result": "pass", "replies": [{"text": "x", "calls": [{"tool": "a", "args": {}}]}]}], "a call of example 1 has unknown keys: args"),
    ([{"result": "pass", "replies": [{"text": "x", "calls": [{"tool": "a", "input": [1]}]}]}], "its input must be a mapping"),
])
def test_mistakes_in_an_example(examples, reason):
    with pytest.raises(CaseError, match=reason):
        Case(**case().to_dict(), examples=examples)


def test_a_report_leaves_the_examples_out():
    """They don't change what the agent gets, so a case with a new example is still the same case."""
    act = spec(lambda *_: Reply("4200"))
    old, new = evaluate(act, [case()], runs=1), evaluate(act, [with_examples(example("pass", "4200"))], runs=1)
    assert "examples" not in json.loads(new.to_json())["cases"][0]["case"]
    assert "Edited" not in str(compare([old, new]))


def test_validate_reports_examples(tmp_path, capsys):
    text = (ROOT / "examples/calendar_agent/cases/move_meeting.yaml").read_text(encoding="utf-8")
    (tmp_path / "a.yaml").write_text(text, encoding="utf-8")
    command = ["validate", str(tmp_path), "--target", "examples.calendar_agent.evals"]
    assert main(command) == 0 and capsys.readouterr().out == "1 case, 2 examples, 0 problems\n"
    assert main([*command, "--examples"]) == 0
    out = capsys.readouterr().out
    assert "move_meeting_respects_saved_preference, example 1: pass\n" in out
    assert "example 2: fail, changed: calendar: got {who: Sam, when: Thu 09:00}, expected {who: Sam, when: Thu 15:00}" in out
    (tmp_path / "a.yaml").write_text(text.replace("    calendar: [{who: Sam, when: Thu 15:00}]", "    calendar: any")
                                     .replace("answer: {contains: 3pm}", "answer: {contains: Thursday}")
                                     .replace("inbox: [{to: sam@example.com, contains: 3pm}]", "inbox: any"), encoding="utf-8")
    assert main(command) == 1
    assert "example 2 should fail, and it passes" in capsys.readouterr().out        # the case became too weak


@pytest.mark.parametrize("folder, target", [
    ("examples/calendar_agent/cases", "examples.calendar_agent.evals"), ("examples/support_agent/cases", "examples.support_agent.evals"),
    ("src/agent_evals/starter/cases", "src/agent_evals/starter/evals.py")])
def test_the_examples_of_the_samples_are_right(folder, target, capsys):
    assert main(["validate", str(ROOT / folder), "--target", target]) == 0, capsys.readouterr().out
    assert any(c.examples for c in load_cases(ROOT / folder))
