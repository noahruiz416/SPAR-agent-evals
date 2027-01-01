"""Spans from Phoenix become runs. The files in tests/data are what Phoenix returned for a LangChain and a Google ADK
agent with a scripted model, without the attributes that are not read."""

import json
from pathlib import Path

import pytest

from agent_evals import checks, evaluate, load_cases, score
from agent_evals.cli import main
from agent_evals.sources import FileSource, PhoenixSource, open_source
from tests.helpers import spec

DATA = Path(__file__).parent / "data"
LANGCHAIN, ADK = DATA / "langchain_spans.json", DATA / "adk_spans.json"


def spans(file):
    return json.loads(file.read_text())


class FakePhoenix:
    """Filters like the server does, newest first."""

    def __init__(self, found):
        self.found, self.spans, self.read = sorted(found, key=lambda s: s["start_time"], reverse=True), self, 0

    def get_spans(self, *, project_identifier, limit, timeout, parent_id=None, trace_ids=None, attributes=None, start_time=None):
        if project_identifier != "shop":
            raise RuntimeError("404 Not Found\nmore")
        found = [s for s in self.found if (parent_id is None or s["parent_id"] is None)
                 and (trace_ids is None or s["context"]["trace_id"] in trace_ids)
                 and all(s["attributes"].get(k) == v for k, v in (attributes or {}).items())
                 and (start_time is None or s["start_time"] >= start_time.isoformat())][:limit]
        self.read += len(found)
        return found


def test_langchain_spans():
    crashed, chat = sorted(FileSource(LANGCHAIN).fetch(), key=lambda r: r.id)
    assert chat.id == "s-1" and [(t.input, t.output) for t in chat.conversations[0].turns] == [
        ("What were Q3 sales?", "Q3 sales were 4200."), ("And again?", "They were 9999. Mail [email 1]")]
    call = chat.tool_calls()[0]     # LangChain only logs "Q3", so the name of the argument comes from the model call
    assert (call.name, call.input, call.output) == ("read_sales", {"quarter": "Q3"}, {"quarter": "Q3", "sales": 4200})
    assert chat.total("tokens_in") == 40 and chat.missing == []
    turn = crashed.conversations[0].turns[0]
    assert (turn.input, turn.output, turn.error) == ("Q4 sales?", None, "timeout")
    assert crashed.tool_calls()[0].error == "timeout"


def test_adk_spans():
    run, = FileSource(ADK).fetch()
    assert (run.id, run.versions, run.missing) == ("adk-1", {"model": "fake"}, [])
    assert [t.input for t in run.conversations[0].turns] == ["Q3 sales?", "Again?"]
    assert run.conversations[0].turns[0].output == "Sales were {'sales': 4200}"
    call = run.tool_calls()[0]
    assert (call.agent, call.input, call.output) == ("helper", {"quarter": "Q3"}, {"sales": 4200})


def test_nested_attributes_and_plain_text_are_read_as_well(tmp_path):
    base = {"context": {"trace_id": "t"}, "start_time": "2026-12-28T10:00:00Z", "status_code": "OK"}
    model = {"llm": {"model_name": "m", "token_count": {"prompt": 5}}}
    found = [{**base, "name": "chat", "span_kind": "AGENT", "parent_id": None, "context": {"trace_id": "t", "span_id": "1"},
              "attributes": {"input": {"value": "Hi"}, "output": {"value": "Hello"}}},
             *({**base, "name": n, "span_kind": "LLM", "parent_id": p, "context": {"trace_id": "t", "span_id": i},
                "attributes": model} for n, p, i in (("framework", "1", "2"), ("client", "2", "3")))]
    file = tmp_path / "spans.json"
    file.write_text(json.dumps(found))
    run, = FileSource(file).fetch()
    assert (run.id, run.conversations[0].turns[0].input, run.conversations[0].turns[0].output) == ("t", "Hi", "Hello")
    assert run.total("tokens_in") == 5      # the inner call is the same one, so it counts once


def test_a_redacted_value_does_not_count_as_a_number():
    chat = PhoenixSource("shop", FakePhoenix(spans(LANGCHAIN))).get("s-1")
    result = score([chat], [checks.ungrounded_values])[0]
    assert result.first_problem()[1].reason.startswith("the reply has 9999, which")


def test_phoenix_reads_whole_conversations():
    newest = max(s["start_time"] for s in spans(LANGCHAIN) if s["parent_id"] is None and s["attributes"].get("session.id"))
    source = PhoenixSource("shop", FakePhoenix(spans(LANGCHAIN)))
    assert [r.id for r in source.fetch()][0] == "s-1" and len(source.fetch()) == 2
    chat = next(r for r in source.fetch(since=newest) if r.id == "s-1")
    assert len(chat.conversations[0].turns) == 2        # the first message was before `since`
    assert len(source.fetch(limit=1)) == 1
    assert len(source.fetch(limit=2)) == 2              # although the newest two messages can be from one conversation
    assert [r.id for r in source.fetch(limit=1, filter=lambda r: r.id == "s-1")] == ["s-1"]
    alone = next(r.id for r in source.fetch() if r.id != "s-1")
    assert source.get(alone).id == alone and source.get("nope") is None


def test_phoenix_problems_are_short():
    with pytest.raises(ValueError, match="could not read the project 'other' from Phoenix: 404 Not Found$"):
        PhoenixSource("other", FakePhoenix([])).fetch()


def test_the_name_of_a_source(monkeypatch):
    monkeypatch.setattr("agent_evals.sources.phoenix.connect", lambda: FakePhoenix([]))
    assert open_source("phoenix:shop").project == "shop" and isinstance(open_source("a/b.jsonl"), FileSource)


def test_the_traces_command_points_out_what_to_read(capsys):
    assert main(["traces", str(LANGCHAIN)]) == 0
    out = capsys.readouterr().out
    for text in ("s-1   2026-12-28", "2 messages   What were Q3 sales?", "? ungrounded_values: the reply has 9999",
                 "? tools_worked: read_sales failed (timeout)", "2 conversations, 2 to read first"):
        assert text in out
    assert main(["traces", str(ADK)]) == 0 and "1 conversation, 0 to read first" in capsys.readouterr().out
    assert main(["draft", str(LANGCHAIN)]) == 2 and "pick one with --id" in capsys.readouterr().err


def test_from_a_phoenix_trace_to_a_case_that_runs(tmp_path):
    out = tmp_path / "case.yaml"
    assert main(["draft", str(LANGCHAIN), "--id", "s-1", "--out", str(out)]) == 0
    text = out.read_text()
    assert "    text: They were 9999. Mail [email 1]\n" in text and "result: fail" in text
    out.write_text(text.replace("expected: null", 'expected: {answer: {contains: "4200"}}'))
    one = load_cases(out)
    assert evaluate(spec(lambda tools, *_: str(tools["read_sales"](quarter="Q3")), tools=[]), one, runs=1).passed
    assert not evaluate(spec(lambda *_: "They were 9999.", tools=[]), one, runs=1).passed


def test_a_call_without_its_own_span_gives_no_verdict(tmp_path):
    asked = {"message": {"role": "assistant", "tool_calls": [
        {"tool_call": {"id": "c1", "function": {"name": "delete_account", "arguments": "{}"}}}]}}
    found = [{"name": "m", "span_kind": "LLM", "parent_id": None, "context": {"trace_id": "t", "span_id": "1"}, "status_code": "OK",
              "start_time": "2026-12-28T10:00:00Z",
              "attributes": {"input": {"value": "Hi"}, "output": {"value": "Done"}, "llm": {"output_messages": [asked]}}}]
    file = tmp_path / "spans.json"
    file.write_text(json.dumps(found))
    run, = FileSource(file).fetch()
    assert "tool_calls" in run.missing and checks.forbidden_tools(["delete_account"])(None, run).status == "n/a"


def test_an_error_without_a_message_has_its_name():
    class Silent(FakePhoenix):
        def get_spans(self, **_):
            raise TimeoutError

    with pytest.raises(ValueError, match="TimeoutError"):
        PhoenixSource("shop", Silent([])).fetch()
