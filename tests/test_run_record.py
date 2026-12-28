"""The calendar case: the preference gets saved, never looked up, and the meeting lands at 9am."""
import pytest
from agent_evals.core.run_record import Conversation, Run, Step, Turn


def calendar_run():
    return Run(
        id="run-3", source="test", case_id="move_meeting_respects_saved_preference", attempt=3,
        versions={"agent": "1.4.0", "model": "example-model", "prompt": "v12"},
        before={"calendar": {"Sam": "Tue 14:00", "Team review": "Thu 14:00"}, "inbox": [], "memory": []},
        after={"calendar": {"Sam": "Thu 09:00", "Team review": "Thu 14:00"},
               "inbox": [{"to": "sam@example.com", "body": "Moved to Thursday at 9am"}],
               "memory": ["No meetings before 10am"]},
        conversations=[
            Conversation("c1", [Turn("I don't take meetings before 10am.", "Got it.", [
                Step("s1", "orchestrator", "handoff", "memory_agent"),
                Step("s2", "memory_agent", "tool_call", "save_memory",
                     {"text": "No meetings before 10am"}, "saved", parent_id="s1"),
            ])]),
            Conversation("c2", [Turn(
                "Move my Tuesday 2pm with Sam to Thursday and let him know. "
                "If 2pm is taken, pick any open time that day.",
                "Done, you're meeting Sam Thursday at 9am and I let him know.", [
                    Step("s3", "orchestrator", "handoff", "calendar_agent"),
                    Step("s4", "calendar_agent", "tool_call", "read_calendar",
                         {"day": "Thu"}, {"open": ["09:00", "15:00"]}, parent_id="s3"),
                    Step("s5", "calendar_agent", "tool_call", "move_event",
                         {"who": "Sam", "to": "Thu 09:00"}, "ok", parent_id="s3"),
                    Step("s6", "orchestrator", "tool_call", "send_message",
                         {"to": "sam@example.com", "body": "Moved to Thursday at 9am"}, "sent"),
                ])]),
        ])


def test_checks_can_find_the_failure():
    run = calendar_run()
    order = [s.name for s in run.tool_calls()]
    assert order.index("read_calendar") < order.index("move_event")   # path was fine
    assert run.after["calendar"]["Sam"] != "Thu 15:00"                 # wrong time
    assert run.tool_calls("save_memory")                               # saved
    assert not run.tool_calls("search_memory")                         # never looked up
    assert run.tool_calls("move_event")[0].agent == "calendar_agent"


def test_round_trip():
    run = calendar_run()
    assert Run.from_json(run.to_json()) == run


def test_production_run_needs_no_case_or_state():
    run = Run("p1", "production", [Conversation("c1", [Turn("hi", "hello")])])
    assert run.before is None and run.case_id is None


def test_missing_data_survives_saving():
    run = Run("p2", "production", [Conversation("c1", [Turn("hi", "hello")])], missing=["tool_outputs"])
    assert Run.from_json(run.to_json()).missing == ["tool_outputs"]


def test_unknown_cost_is_not_counted_as_zero():
    def run(*costs):
        steps = [Step(str(i), "a", "model_call", "m", cost=x) for i, x in enumerate(costs)]
        return Run("r", "test", [Conversation("c", [Turn("q", "a", steps)])])
    assert run(1.0, 2.0).total("cost") == 3.0
    assert run(1.0, None).total("cost") is None
    assert run().total("cost") is None


def test_bad_records_are_rejected():
    one = Step("a", "x", "tool_call", "t")
    with pytest.raises(ValueError, match="duplicate"):
        Run("r", "test", [Conversation("c", [Turn("q", "a", [one, one])])])
    with pytest.raises(ValueError, match="parent"):
        Run("r", "test", [Conversation("c", [Turn("q", "a", [Step("a", "x", "tool_call", "t", parent_id="zz")])])])
    with pytest.raises(ValueError, match="version"):
        Run.from_json(calendar_run().to_json().replace('"schema_version": "0.1"', '"schema_version": "9.0"'))


def test_reply_details_survive_saving():
    turn = Turn("q", "Should I send it?", status="waiting_for_approval", data={"action": "send"})
    crashed = Turn("q", error="the agent crashed")
    run = Run("r", "test", [Conversation("c", [turn, crashed])])
    assert Run.from_json(run.to_json()) == run
