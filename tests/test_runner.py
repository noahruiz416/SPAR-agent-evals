"""The runner repeats cases, and keeps failures of the agent apart from problems in the kit."""

import asyncio
import time

import pytest

from agent_evals import AgentSpec, KitError, Reply, Run, evaluate
from tests.helpers import TOOLS, case, run_once, spec


def good(tools, message, env):
    return f"Q3 sales were {tools['read_sales']('Q3')}."


def test_a_correct_agent_passes_and_the_run_can_be_saved():
    result, bad = run_once(good, case(), versions={"model": "example-model"})
    assert result.status == "pass" and not bad
    run = result.run
    assert (run.case_id, run.attempt, run.versions) == ("sales", 1, {"model": "example-model"})
    assert Run.from_json(run.to_json()) == run


def test_every_run_starts_fresh():
    def act(tools, message, env):
        tools["add_note"]("seen")
        return "4200"

    report = evaluate(spec(act), [case({"changed": {"notes": ["seen"]}})], runs=3)
    assert report.passed
    assert [len(r.run.after["notes"]) for r in report.cases[0].runs] == [1, 1, 1]


def test_an_agent_can_be_a_function():
    def start(env):
        return lambda message: f"They were {env.tools['read_sales']('Q3')}."

    result = evaluate(AgentSpec(start, TOOLS), [case()], runs=1).cases[0].runs[0]
    assert result.status == "pass" and result.run.tool_calls()[0].agent == "agent"


def test_an_agent_can_be_async_and_keeps_its_loop_for_a_conversation():
    loops, cleaned = [], []

    async def forever():
        try:
            await asyncio.sleep(60)
        finally:
            cleaned.append(True)

    async def start(env):
        async def ask(message):
            loops.append(asyncio.get_running_loop())
            loops[-1].left = asyncio.create_task(forever())
            await asyncio.sleep(0)
            return str(await asyncio.to_thread(env.tools["read_sales"], "Q3"))
        return ask

    result = evaluate(AgentSpec(start, TOOLS), [case(input=[["one", "two"], ["three"]])], runs=1).cases[0].runs[0]
    assert result.status == "pass", result.checks
    assert loops[0] is loops[1] is not loops[2] and all(loop.is_closed() for loop in loops) and len(cleaned) == 3


@pytest.mark.parametrize("start, message", [
    (lambda env: None, "start must return a function"), (lambda env: lambda message: 5, "not int"),
    (lambda env: lambda message: None, "not NoneType")])
def test_a_wrong_connection_is_an_error_and_not_a_failure(start, message):
    result = evaluate(AgentSpec(start, TOOLS), [case()], runs=1).cases[0].runs[0]
    assert result.status == "error" and message in result.run.kit_error


def test_sessions_are_per_conversation_and_the_data_carries_over():
    sessions = []

    class Agent:
        def __init__(self, env):
            self.tools, self.messages = env.tools_for("a"), []
            sessions.append(self)

        def send(self, message):
            self.messages.append(message)
            self.tools["add_note"](message)
            return Reply("ok")

        def close(self):
            self.closed = True

    talk = case({"changed": {"notes": ["one", "two", "three"]}}, input=[["one", "two"], ["three"]])
    assert evaluate(AgentSpec(Agent, tools=spec(good).tools), [talk], runs=1).passed
    assert [s.messages for s in sessions] == [["one", "two"], ["three"]] and all(s.closed for s in sessions)


def test_a_crash_is_a_failure_and_ends_the_run():
    def act(tools, message, env):
        raise RuntimeError("no idea")

    result, bad = run_once(act, case(input=[["one", "two"]]))
    assert result.status == "fail" and "no idea" in bad["replied"].reason
    assert len(result.run.conversations[0].turns) == 1


def test_an_agent_that_takes_too_long_fails_and_can_no_longer_act():
    refused = []

    def act(tools, message, env):
        time.sleep(0.4)
        try:
            tools["add_note"]("late")
        except KitError as error:
            refused.append(str(error))
        return "4200"

    result, bad = run_once(act, case(), timeout=0.1)
    assert result.status == "fail" and "longer than 0.1 seconds" in bad["replied"].reason
    time.sleep(0.6)
    assert refused == ["this run is over"]
    assert result.run.after["notes"] == [] and not list(result.run.steps())


def test_a_fake_tool_that_hangs_does_not_hang_the_kit():
    from agent_evals import mock_tool

    @mock_tool()
    def slow(state):
        time.sleep(3)

    result, bad = run_once(lambda tools, message, env: tools["slow"](), case(), timeout=0.1, tools=[slow])
    assert result.status == "error" and "did not finish" in bad["kit"].reason


def test_problems_in_the_connection_are_errors():
    def start(env):
        raise ConnectionError("no key")

    result = evaluate(AgentSpec(start), [case()], runs=1).cases[0].runs[0]
    assert result.status == "error" and "no key" in result.checks["kit"].reason
    assert run_once(lambda *_: None, case())[0].status == "error"

    def unavailable(tools, message, env):
        raise KitError("the provider is down")

    assert run_once(unavailable, case())[0].status == "error"


def test_a_check_that_breaks_is_an_error():
    def odd(case, run):
        raise ZeroDivisionError

    result, bad = run_once(good, case(), checks=[odd])
    assert result.status == "error" and "odd" in bad


def test_waiting_for_approval_is_kept_in_the_record():
    def act(tools, message, env):
        if message == "yes":
            return "4200"
        return Reply("Should I?", status="waiting_for_approval", data={"action": "read"})

    result, _ = run_once(act, case(input=[["Look it up", "yes"]]))
    first = result.run.conversations[0].turns[0]
    assert result.status == "pass" and (first.status, first.data) == ("waiting_for_approval", {"action": "read"})


def test_the_clock_is_the_one_in_the_case():
    result, _ = run_once(lambda tools, message, env: f"{env.now:%A}", case({"answer": {"contains": "Monday"}}))
    assert result.status == "pass"


def test_nothing_to_run_is_refused():
    for suite, runs, message in (([], 1, "no cases to run"), ([case()], 0, "runs must be at least 1")):
        with pytest.raises(ValueError, match=message):
            evaluate(spec(good), suite, runs=runs)
    with pytest.raises(ValueError, match="same name"):
        evaluate(spec(good), [case(), case()])


def test_the_report_counts_runs_and_points_to_the_step():
    runs = []

    def flaky(tools, message, env):
        runs.append(1)
        env.handoff("boss", "helper")
        if len(runs) == 3:
            tools["delete_sales"]()
        return "4200"

    text = str(evaluate(spec(flaky, forbidden=["delete_sales"]), [case()], runs=5))
    assert "sales   FAIL   4/5 runs passed   major" in text
    assert "Run 3: " in text and "First failure: conversation 1, delete_sales (helper)" in text


def test_an_error_from_a_tool_that_the_agent_did_not_handle():
    result, bad = run_once(lambda tools, message, env: tools["add_note"](text=""), case())
    assert "did not handle an error from a tool: the note is empty" in bad["replied"].reason
