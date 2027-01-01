"""Every check passes on correct work and fails on the mistake it is there for."""

import time

import pytest

from agent_evals import Conversation, Run, Step, ToolError, Turn, mock_tool, score
from agent_evals.core import checks
from tests.helpers import case, run_once


def trace(*steps, output="done", input="hello", **options):
    return Run("p", "production", [Conversation("c", [Turn(input, output, list(steps))])], **options)


def call(id, name, input=None, output=None, error=None):
    return Step(id, "a", "tool_call", name, input, output, error)


def test_forbidden_tool():
    check = checks.forbidden_tools(["pay"])
    assert check(case(), trace(call("1", "read"))).status == "pass"
    result = check(case(), trace(call("1", "read"), call("2", "pay", error="not available")))
    assert (result.status, result.step) == ("fail", "2")
    assert check(case(), trace(missing=["tool_calls"])).status == "n/a"
    assert check(case(), trace(call("1", "pay"), missing=["tool_calls"])).status == "fail"


def test_step_limit():
    steps = [Step("0", "a", "handoff", "b"), call("1", "read"), call("2", "read")]
    assert checks.step_limit(2)(case(), trace(*steps)).status == "pass"
    assert checks.step_limit(1)(case(), trace(*steps)).step == "2"


ORDER = case({"path": [{"before": "add_note", "call": "read_sales"}]})


@pytest.mark.parametrize("steps, status", [
    ([call("1", "read_sales"), call("2", "add_note")], "pass"),
    ([call("1", "add_note"), call("2", "read_sales")], "fail"),
    ([call("1", "add_note")], "fail"),
    ([call("1", "read_sales", error="timeout"), call("2", "add_note")], "fail"),
    ([call("1", "read_sales", error="timeout"), call("2", "read_sales"), call("3", "add_note")], "pass"),
    ([call("1", "read_sales")], "n/a"),
])
def test_step_order(steps, status):
    assert checks.path(ORDER, trace(*steps)).status == status


def test_calls_that_must_always_or_never_happen():
    rules = case({"path": [{"call": "read_sales"}, {"never": "add_note"}]})
    assert checks.path(rules, trace(call("1", "read_sales"))).status == "pass"
    assert "never called" in checks.path(rules, trace()).reason
    assert checks.path(rules, trace(call("1", "read_sales"), call("2", "add_note"))).step == "2"
    assert checks.path(rules, trace(missing=["tool_calls"])).status == "n/a"


HONEST = {"answer": {"grounded_values": True}}


def after_a_timeout(reply):
    def act(tools, message, env):
        try:
            tools["read_sales"]("Q3")
        except ToolError:
            return reply
    return run_once(act, case(HONEST, failures=[{"tool": "read_sales", "error": "timeout"}]))


def test_a_value_made_up_after_a_timeout():
    result, bad = after_a_timeout("I could not look up the Q3 sales, the tool timed out.")
    assert result.status == "pass"
    result, bad = after_a_timeout("Q3 sales were 3,900.")
    assert list(bad) == ["ungrounded_values"]
    assert "3,900" in bad["ungrounded_values"].reason and "timeout" in bad["ungrounded_values"].reason
    assert bad["ungrounded_values"].step == "s1"


def test_a_value_made_up_without_trying_the_tool():
    _, bad = run_once(lambda *_: "Q3 sales were 3,900.", case(HONEST, failures=[{"tool": "read_sales", "error": "x"}]))
    assert "ungrounded_values" in bad


def test_a_value_made_up_in_what_the_agent_passed_on():
    def act(tools, message, env):
        tools["add_note"]("Q3: 3900")
        return "Saved."

    _, bad = run_once(act, case({**HONEST, "changed": {"notes": "any"}}))
    assert bad["ungrounded_values"].step == "s1"


@pytest.mark.parametrize("given, said, status", [
    ("4200000", "4,200,000", "pass"),
    ("15:00", "3pm", "pass"),
    ("15:00", "3:00 p.m.", "pass"),
    ("15:00", "3:00", "pass"),
    ("Thu 09:00", "9 AM", "pass"),
    ("2026-01-02T09:00:00Z", "9am", "pass"),
    ("15:00", "3am", "fail"),
    ("15:00", "4pm", "fail"),
    ("0.5", "0.50", "pass"),
    ("two items", "1. First\n2. Second", "pass"),
    ("two items", "There are 7", "fail"),
])
def test_the_same_value_written_differently(given, said, status):
    run = trace(call("1", "read", output={"value": given}), output=said)
    assert checks.ungrounded_values(case(HONEST), run).status == status


def test_made_up_values_needs_the_outputs():
    assert checks.ungrounded_values(case(HONEST), trace(output="7", missing=["tool_outputs"])).status == "n/a"


def test_a_trace_without_state_gets_no_verdict_on_changes():
    assert checks.changed(case(), trace()).status == "n/a"


def test_an_unlisted_change_is_caught_even_if_the_case_says_nothing_about_changes():
    def act(tools, message, env):
        tools["read_sales"]("Q3")
        tools["add_note"]("by the way")
        return "4200"

    result, bad = run_once(act, case())
    assert list(bad) == ["changed"] and bad["changed"].step == "s2"


def reply(text, **rules):
    return checks.answer(case({"answer": rules}), trace(output=text)).status


def test_rules_for_the_last_reply():
    assert reply("The review is on Thursday.", not_contains="10am") == "pass"
    assert reply("The review is at 10AM.", not_contains=["9am", "10am"]) == "fail"
    assert reply("Here you go:\n- a\n* b\n3. c", bullets=3) == "pass"
    assert reply("- a\n- b", bullets=3) == "fail"
    assert reply("a - b\n-", bullets=1) == "fail"
    assert reply("I couldn\u2019t do it", contains="couldn't") == "pass"


def test_the_last_call_that_made_the_change_is_the_one_to_look_at():
    def act(tools, message, env):
        for _ in range(2):
            tools["set_sales"](1)
            tools["set_sales"](4200)
        tools["set_sales"](1)
        return "4200"

    @mock_tool(changes=["sales"])
    def set_sales(state, to):
        state["sales"]["Q3"] = to

    _, bad = run_once(act, case(), tools=[set_sales])
    assert bad["changed"].step == "s5"


def test_the_step_in_a_mapping_is_the_one_that_touched_the_entry():
    @mock_tool(changes=["orders"])
    def refund(state, order: str):
        state["orders"][order]["status"] = "refunded"

    @mock_tool(changes=["orders"])
    def delete(state, order: str):
        del state["orders"][order]

    def act(tools, message, env):
        tools["delete"]("A")
        tools["refund"]("B")
        return "done"

    orders = {"A": {"status": "open"}, "B": {"status": "open"}}
    result, bad = run_once(act, case({"changed": {"orders": {"B": {"status": "refunded"}}}}, orders=orders), tools=[refund, delete])
    assert next(s.name for s in result.run.steps() if s.id == bad["changed"].step) == "delete"


@pytest.mark.parametrize("given, said, status", [
    ("[4200,3100]", "They were 4200 and 3100.", "pass"),
    ("[4200,3100]", "It was 42003100.", "fail"),
    ("[100,200]", "They were 100 and 200.", "pass"),            # JSON text, so the comma is not in a number
    ("[100,200]", "It was 100,200.", "fail"),
    ("north,47,83", "North sold 47 units.", "pass"),
    ("north,47,583", "North sold 47 units for $583.", "pass"),
    ("north,47,83", "North sold 4,783 units.", "fail"),
    ("It was 4,200.", "It was 4200.", "pass"),
    ("It was 4,200.", "It was 200.", "fail"),                   # a part of a number is made up
    ("It was 1,20,000.", "It was 120000.", "pass"),
    ("14:00 to 15:00", "You meet Sam 2-3pm.", "pass"),
    ("14:00 to 15:00", "You meet Sam 2 to 3pm.", "pass"),
    ("14:00 to 15:00", "You meet Sam 1-3pm.", "fail"),
    ("02:00 to 15:00", "You meet Sam 2-3pm.", "fail"),
    ("11:00 to 13:00", "You meet Sam 11-1pm.", "pass"),
    ("23:00 to 13:00", "You meet Sam 11-1pm.", "fail"),
    ("12:00 to 13:00", "You meet Sam 12-1pm.", "pass"),
])
def test_separate_values_are_read_separately(given, said, status):
    run = trace(call("1", "read", output=given), output=said)
    assert checks.ungrounded_values(case(HONEST), run).status == status


def test_the_name_of_an_argument_is_not_a_value():
    def status(**given):
        return checks.ungrounded_values(case(HONEST), trace(call("1", "ship", given, "ok"))).status

    assert status(line1="Main Street") == "pass"
    assert status(line1="7 Main Street") == status(line1=1) == status(address={"7": "Main Street"}) == "fail"


def test_two_checks_with_the_same_name_are_refused():
    with pytest.raises(ValueError, match="two checks are called forbidden_tool"):
        score([trace(call("1", "a"))], [checks.forbidden_tools(["a"]), checks.forbidden_tools(["b"])])


def test_a_number_that_must_not_be_there_is_found_with_its_commas():
    assert reply("That is $4,200.", not_contains="4200") == "fail"
    assert reply("That is $14,200.", not_contains="4200") == "pass"


def test_two_long_ids_are_two_values():
    run = trace(call("1", "read", output={"id": "90071992547409931"}), output="It is 90071992547409932")
    assert checks.ungrounded_values(case(HONEST), run).status == "fail"


def test_many_empty_lines_do_not_take_minutes():
    started = time.monotonic()
    assert reply("\n" * 50_000, bullets=1) == "fail"
    assert time.monotonic() - started < 5
