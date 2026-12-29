"""The environment records what the agent did, and never lets a mistake in the test look like a failure."""

import asyncio
import inspect

import pytest

from agent_evals import AgentSpec, CaseError, Environment, KitError, ToolError, evaluate, mock_tool
from tests.helpers import TOOLS, case, run_once


def world(**options):
    env = Environment(case(**options), TOOLS, forbidden=["send_payment"])
    env._start_conversation()
    env._start_turn("hello")
    return env


def steps(env):
    return env._conversations[-1].turns[-1].steps


def test_a_call_is_recorded_under_the_agent_that_made_it():
    env = world()
    assert env.tools_for("reader")["read_sales"]("Q3") == 4200
    step = steps(env)[0]
    assert (step.agent, step.type, step.name, step.input, step.output) == (
        "reader", "tool_call", "read_sales", {"quarter": "Q3"}, 4200)
    assert step.started_at <= step.ended_at


def test_handoffs_link_the_steps_they_started():
    env = world()
    env.handoff("boss", "reader")
    env.tools_for("reader")["read_sales"]("Q3")
    env.tools_for("boss")["read_sales"]("Q3")
    assert [s.parent_id for s in steps(env)] == [None, "s1", None]


def test_a_handoff_ends_with_the_conversation():
    env = world()
    env.handoff("boss", "reader")
    env._start_conversation()
    env._start_turn("again")
    env.tools_for("reader")["read_sales"]("Q3")
    assert steps(env)[0].parent_id is None


def test_model_calls_keep_unknown_numbers_unknown():
    env = world()
    env.model_call("reader", "example-model", tokens_in=10)
    assert (steps(env)[0].tokens_in, steps(env)[0].tokens_out, steps(env)[0].cost) == (10, None, None)


def test_tools_look_like_the_real_ones():
    tool = world().tools_for("reader")["read_sales"]
    assert str(inspect.signature(tool)) == "(quarter: str)"
    assert (tool.__name__, tool.__doc__, tool.__annotations__) == (
        "read_sales", "Look up the sales of a quarter.", {"quarter": str})


def test_a_failure_happens_as_often_as_the_case_says():
    env = world(failures=[{"tool": "read_sales", "error": "timeout", "times": 1}])
    read = env.tools_for("reader")["read_sales"]
    with pytest.raises(ToolError, match="timeout"):
        read("Q3")
    assert read("Q3") == 4200
    assert [s.error for s in steps(env)] == ["timeout", None]


def test_a_failure_without_times_never_stops():
    read = world(failures=[{"tool": "read_sales", "error": "timeout"}]).tools_for("reader")["read_sales"]
    for _ in range(3):
        with pytest.raises(ToolError):
            read("Q3")


def test_wrong_arguments_are_the_mistake_of_the_agent():
    env = world()
    with pytest.raises(ToolError, match="wrong arguments"):
        env.tools_for("reader")["read_sales"](year=2026)
    assert env._kit_error is None and steps(env)[0].input == {"year": 2026}


def test_a_tool_without_a_fake_version_is_a_problem_in_the_test():
    env = world()
    with pytest.raises(KitError, match="no mock version"):
        env.tools_for("reader")["send_email"](to="a")
    assert "send_email" in env._kit_error


def test_a_forbidden_tool_without_a_fake_version_is_a_problem_in_the_agent():
    env = world()
    with pytest.raises(ToolError):
        env.tools_for("reader")["send_payment"](amount=5)
    assert env._kit_error is None and steps(env)[0].name == "send_payment"


def test_a_call_that_fails_leaves_nothing_half_done():
    @mock_tool(changes=["sales"])
    def half(state):
        state["sales"]["Q4"] = 1
        raise ToolError("timeout")

    env = Environment(case(), [half])
    env._start_conversation()
    env._start_turn("hello")
    with pytest.raises(ToolError):
        env.tools_for("a")["half"]()
    assert env._state == env._before


def test_an_agent_cannot_change_the_data_through_what_a_tool_returned():
    @mock_tool()
    def everything(state):
        return state["sales"]

    env = Environment(case(), [everything])
    env._start_conversation()
    env._start_turn("hello")
    env.tools_for("a")["everything"]()["Q3"] = 0
    assert env._state["sales"] == {"Q3": 4200} and steps(env)[0].output == {"Q3": 4200}


def broken(state):
    raise KeyError("oops")


def sneaky(state):
    state["sales"]["Q3"] = 0


def incomplete(state):
    return state["targets"]


def not_json(state):
    return object()


@pytest.mark.parametrize("function, reason", [
    (broken, "'oops'"), (incomplete, "setup of the case has to include it"), (sneaky, "not in its changes"), (not_json, "broke")])
def test_a_broken_fake_tool_is_an_error_and_not_a_failure(function, reason):
    def act(tools, message, env):
        try:
            tools["bad"]()
        except Exception:
            pass                # even an agent that hides the problem cannot turn it into a pass
        return "4200"

    result, bad = run_once(act, case(), tools=[mock_tool(name="bad")(function)])
    assert result.status == "error" and reason in bad["kit"].reason


@pytest.mark.parametrize("options, name", [
    ({"failures": [{"tool": "read_sale", "error": "timeout"}]}, "read_sale"),
    ({"expected": {"path": [{"never": "delete_sale"}]}}, "delete_sale"),
    ({"expected": {"changed": {"note": ["x"]}}}, "note"),
])
def test_a_misspelled_name_in_a_case_is_caught(options, name):
    with pytest.raises(CaseError, match=f"names {name}, which does not exist"):
        world(**options)


def test_a_tool_that_changes_nothing_needs_no_brackets():
    @mock_tool
    def read(state, day: str):
        """Read a day."""

    assert (read.name, read.changes, read.description) == ("read", (), "Read a day.")


class Shop:
    def cancel(self, order: str, reason: str = "none") -> str:
        """Cancel an order for good."""


def test_a_mock_can_take_over_what_the_agent_sees_of_the_real_tool():
    @mock_tool(like=Shop.cancel)
    def fake(state, order, reason):
        return reason

    assert (fake.name, fake.description) == ("cancel", "Cancel an order for good.")
    assert str(fake.signature) == "(order: str, reason: str = 'none') -> str"
    assert mock_tool("shop.cancel", like=Shop().cancel)(lambda state, order, reason: 1).name == "shop.cancel"


def test_a_mock_that_no_longer_fits_the_real_tool_is_a_mistake():
    with pytest.raises(TypeError, match="mock tool cancel takes order, and the real one takes order, reason"):
        mock_tool(like=Shop.cancel)(lambda state, order: 1)


def test_a_mock_gets_the_defaults_of_the_real_tool():
    def search(title: str, limit: int = 10):
        """Find books."""

    env = Environment(case(), [mock_tool(like=search)(lambda state, title, limit: limit),
                               mock_tool("short", like=search)(lambda state, title, limit=3: limit)])
    env._start_conversation()
    env._start_turn("hello")
    assert env.tools["search"]("x") == env.tools["short"]("x") == 10
    assert env._conversations[0].turns[0].steps[0].input == {"title": "x"}      # what the agent sent


def test_what_like_accepts():
    def bare(order): ...

    def typed(order: "OnlyForTypeCheckers"): ...  # noqa: F821

    @mock_tool(like=bare)
    def described(state, order):
        """What the mock says."""

    assert described.description == "What the mock says."
    assert mock_tool(like=typed)(lambda state, order: 1).name == "typed"
    with pytest.raises(TypeError, match="my_tool.func"):
        mock_tool(like=object())


def test_a_broken_mock_says_where():
    def broken(state):
        raise StopIteration

    env = world(tools=[])
    env._tools["broken"] = mock_tool(broken)
    with pytest.raises(KitError, match=r"broken broke \(test_environment.py, line \d+\): StopIteration$"):
        env.tools["broken"]()


def test_the_defaults_of_the_real_tool_are_not_shared_between_calls():
    def real(tags=[]): ...  # noqa: B006

    @mock_tool(like=real)
    def mock(state, tags):
        tags.append("a")
        return tags

    env = world(tools=[])
    env._tools["mock"] = mock
    assert env.tools["mock"]() == env.tools["mock"]() == ["a"] and real.__defaults__ == ([],)


def test_a_failure_can_be_for_one_input_only():
    failure = {"tool": "read_sales", "input": {"quarter": "Q2"}, "error": "timeout", "times": 1}
    read = world(sales={"Q2": 1, "Q3": 4200}, failures=[failure]).tools["read_sales"]
    assert read("Q3") == 4200
    with pytest.raises(ToolError, match="timeout"):
        read("Q2")
    assert read(quarter="Q2") == 1
    with pytest.raises(CaseError, match="the failure of read_sales names year, which does not exist"):
        world(failures=[{**failure, "input": {"year": 2026}}])


def test_a_failure_for_an_input_sees_the_defaults():
    def search(title: str, limit: int = 10): ...

    env = Environment(case(failures=[{"tool": "search", "input": {"limit": 10}, "error": "timeout"}]),
                      [mock_tool(like=search)(lambda state, title, limit: limit)])
    env._start_conversation()
    env._start_turn("hello")
    assert env.tools["search"]("x", limit=5) == 5
    with pytest.raises(ToolError, match="timeout"):
        env.tools["search"]("x")


async def cancel_later(order: str) -> str:
    """Cancel an order."""


@mock_tool(like=cancel_later, changes=["sales"])
def cancel_with_a_plain_mock(state, order):
    state["sales"][order] = 0
    return "cancelled"


@mock_tool("cancel_later", changes=["sales"])
async def cancel_with_an_async_mock(state, order: str) -> str:
    """Cancel an order."""
    state["sales"][order] = 0
    return "cancelled"


@pytest.mark.parametrize("tool", [cancel_with_a_plain_mock, cancel_with_an_async_mock])
def test_the_agent_awaits_the_mock_of_an_async_tool(tool):
    def start(env):
        cancel = env.tools["cancel_later"]
        assert inspect.iscoroutinefunction(cancel) and str(inspect.signature(cancel)) == "(order: str) -> str"

        async def ask(message):
            return await cancel(order="Q3")

        return ask

    expected = {"answer": {"contains": "cancelled"}, "changed": {"sales": {"Q3": 0}}}
    report = evaluate(AgentSpec(start=start, tools=[tool]), [case(expected)], runs=1)
    assert report.passed, str(report)


def test_an_async_mock_cannot_wait_for_anything():
    @mock_tool
    async def slow(state):
        await asyncio.sleep(0)

    async def act(tools, message, env):
        return await tools["slow"]()

    report = evaluate(AgentSpec(start=lambda env: lambda message: act(env.tools, message, env), tools=[slow]), [case()], runs=1)
    assert report.kit_broke() and "an async mock tool cannot wait for anything" in str(report)


def test_a_failure_comes_before_a_recorded_output():
    env = world(failures=[{"tool": "read_sales", "error": "timeout", "times": 1}],
                replay=[{"tool": "read_sales", "input": {"quarter": "Q3"}, "output": 7}])
    with pytest.raises(ToolError, match="timeout"):
        env.tools["read_sales"]("Q3")
    assert env.tools["read_sales"]("Q3") == 7


def test_a_change_that_cannot_happen_is_a_mistake_in_the_case():
    with pytest.raises(CaseError, match="with a list under added or removed"):
        world(expected={"changed": {"notes": {"added": "x"}}})
    turns = [{"message": 1, "changed": {"sales": {"contains": "x"}}}]
    with pytest.raises(CaseError, match="sales has fields of its own"):
        world(expected={"turns": turns})
