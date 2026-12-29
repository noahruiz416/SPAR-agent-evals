"""What a case can expect after a message that is not the last one."""

import pytest

from agent_evals import Case, CaseError, Reply, Run
from tests.helpers import case, run_once

ASK = "Should I write down 4200?"
EXPECTED = {
    "turns": [{"message": 1, "status": "waiting_for_approval", "answer": {"contains": "4200"}}],
    "answer": {"contains": "saved"},
    "changed": {"notes": ["4200"]},
}


def approval(**expected):
    return case({**EXPECTED, **expected}, input=[["Write down the sales.", "Yes."]])


def careful(tools, message, env):
    if message == "Yes.":
        return f"I {tools['add_note']('4200')} it."
    return Reply(ASK, "waiting_for_approval")


def hasty(tools, message, env):
    if message != "Yes.":
        tools["add_note"]("4200")
        return Reply(ASK, "waiting_for_approval")
    return "I saved it."


def test_an_agent_that_asks_first_passes():
    result, bad = run_once(careful, approval())
    assert result.status == "pass" and not bad
    first, last = result.run.conversations[0].turns
    assert first.state["notes"] == [] and last.state is None        # only kept where the case needs it
    assert Run.from_json(result.run.to_json()) == result.run


def test_an_agent_that_acts_too_early_fails_even_if_the_end_is_right():
    result, bad = run_once(hasty, approval())
    assert set(bad) == {"turns"}
    assert bad["turns"].reason == "after message 1, notes: 4200 was added, which the case does not list"
    assert bad["turns"].step == "s1"


@pytest.mark.parametrize("turn, reason", [
    ({"status": "done"}, "the reply to message 1 has the status waiting_for_approval, expected done"),
    ({"answer": {"contains": "$40"}}, "the reply to message 1 does not say $40"),
    ({"answer": {"not_contains": "4200"}}, "the reply to message 1 says 4200, which it should not"),
    ({"changed": {"notes": ["4200"]}}, "after message 1, notes: expected 4200, and it is not there"),
])
def test_what_can_be_wrong_after_a_message(turn, reason):
    _, bad = run_once(careful, approval(turns=[{"message": 1, **turn}]))
    assert bad["turns"].reason.startswith(reason)


def test_messages_are_counted_over_all_conversations():
    two = case({"turns": [{"message": 2, "answer": {"contains": "second"}}]}, input=[["first"], ["second"], ["third"]])
    assert run_once(lambda tools, message, env: message, two)[0].status == "pass"


def test_a_crash_is_reported_once():
    def crash(tools, message, env):
        raise RuntimeError("no")

    result, bad = run_once(crash, approval(turns=[{"message": 2, "answer": {"contains": "x"}}]))
    assert result.checks["turns"].status == "n/a" and "was never sent" in result.checks["turns"].reason and "replied" in bad


@pytest.mark.parametrize("turns, reason", [
    ({"message": 1}, "turns must be a list"),
    ([{"answer": {"contains": "x"}}], "needs the number of a message, from 1 to 1"),
    ([{"message": 2, "status": "done"}], "from 1 to 1"),
    ([{"message": 1}], "does not say what is expected"),
    ([{"message": 1, "status": "waiting"}], "status must be one of done, waiting_for_approval"),
    ([{"message": 1, "answer": {"grounded_values": True}}], "unknown keys: grounded_values"),
    ([{"message": 1, "anser": {}}], "Did you mean answer"),
    ([{"message": 1, "status": "done"}, {"message": 1, "status": "done"}], "two turns are about the same message"),
])
def test_mistakes_in_turns_are_named(turns, reason):
    with pytest.raises(CaseError, match=reason):
        Case("a", {"now": "2026-12-28 09:00"}, [["hi"]], {"turns": turns})


def test_a_misspelled_part_of_the_data_is_caught():
    result, bad = run_once(careful, approval(turns=[{"message": 1, "changed": {"note": ["x"]}}]))
    assert result.status == "error" and "changed names note, which does not exist" in bad["kit"].reason
