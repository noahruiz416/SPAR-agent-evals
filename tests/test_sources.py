"""Traces from files can be scored, are cleaned first, and can become a case."""

import json
import time

import pytest

from agent_evals import AgentSpec, ToolError, checks, evaluate, load_cases, mock_tool, score
from agent_evals.cli import main
from agent_evals.sources import FileSource, draft, redactor
from agent_evals.core.examples import play
from examples.calendar_agent.agent import calendar_agent
from examples.calendar_agent.suite import suite
from tests.helpers import TOOLS, case, spec

TURNS = [
    {"session_id": "a", "time": "2026-12-02T10:05:00Z", "input": "And Q4?", "output": "I do not know.",
     "steps": [{"name": "read_sales", "input": {"quarter": "Q4"}, "error": "timeout"}]},
    {"session_id": "b", "time": "2026-12-03T10:00:00Z", "input": "Hello", "output": "Hi"},
    {"session_id": "a", "time": "2026-12-02T10:00:00Z", "input": "Q3 sales?", "output": "4200", "versions": {"model": "m1"},
     "steps": [{"id": 1, "type": "handoff", "name": "helper"},
               {"id": 2, "parent_id": 1, "agent": "helper", "name": "read_sales", "input": {"quarter": "Q3"}, "output": 4200}]},
]


def lines(tmp_path, records=TURNS, name="log.jsonl"):
    file = tmp_path / name
    file.write_text("\n".join(json.dumps(r) for r in records), encoding="utf-8")
    return file


def test_turns_are_joined_by_session_and_put_in_order(tmp_path):
    a, b = FileSource(lines(tmp_path)).fetch()
    assert [t.input for t in a.conversations[0].turns] == ["Q3 sales?", "And Q4?"]
    assert [(s.id, s.parent_id, s.agent, s.type) for s in a.steps()] == [
        ("s1", None, "agent", "handoff"), ("s2", "s1", "helper", "tool_call"), ("s3", None, "agent", "tool_call")]
    assert (a.source, a.versions, a.missing) == ("production", {"model": "m1"}, [])
    assert b.missing == ["model_calls", "tool_calls"]


def test_since_filter_and_limit(tmp_path):
    source = FileSource(lines(tmp_path))
    assert [r.id for r in source.fetch(since="2026-12-02T10:06:00Z")] == ["b"]
    assert [r.id for r in source.fetch(limit=1)] == ["b"]       # the newest
    assert [r.id for r in source.fetch(filter=lambda r: not r.tool_calls())] == ["b"]


def test_a_folder_of_runs_reports_and_a_format_of_your_own(tmp_path):
    report = evaluate(spec(lambda *_: "4200"), [case()], runs=2)
    report.save(tmp_path / "report.json")
    (tmp_path / "run.json").write_text(report.cases[0].runs[0].run.to_json())
    assert len(FileSource(tmp_path).fetch()) == 3
    mine = lines(tmp_path, [{"chat": 1, "q": "hi", "a": "hello"}, {"ping": 1}], "mine.jsonl")
    convert = lambda r: {"session_id": r["chat"], "input": r["q"], "output": r["a"]} if "chat" in r else None
    assert FileSource(mine, convert=convert).fetch()[0].conversations[0].turns[0].output == "hello"


@pytest.mark.parametrize("text", ["{", '{"a": 1}', '{"session_id": "a"}', "5"])
def test_a_bad_line_is_named(tmp_path, text):
    file = tmp_path / "log.jsonl"
    file.write_text('\n' + text)
    with pytest.raises(ValueError, match="line 2|session a"):
        FileSource(file).fetch()


def test_a_trace_can_be_scored_and_gaps_give_no_verdict(tmp_path):
    a, b = FileSource(lines(tmp_path)).fetch()
    rules = [checks.forbidden_tools(["read_sales"]), checks.ungrounded_values]
    assert [{n: x.status for n, x in r.checks.items()} for r in score([a, b], rules)] == [
        {"forbidden_tool": "fail", "ungrounded_values": "pass"}, {"forbidden_tool": "n/a", "ungrounded_values": "n/a"}]
    record = {"session_id": "c", "input": "Q3?", "output": "It was 7.", "steps": [{"name": "read_sales", "input": {}}]}
    gap = FileSource(lines(tmp_path, [record])).fetch()[0]
    assert gap.missing == ["tool_errors", "tool_outputs"]
    assert score([gap], [checks.ungrounded_values])[0].status == "n/a"


PRIVATE = ["ana.lee@mail.example.org", "+1 415 555 0100", "(415) 555-0100", "4111 1111 1111 1111", "4111111111111111",
           "123-45-6789", "sk-abcdefghijklmnop1234", "AKIA" + "ABCDEFGHIJKLMNOP", "Bearer abcdefghijklmnop",
           # put together here, so that a scan for credentials does not stop at them
           "555 123 4567", "AI" + "za" + "b" * 35, "h" + "f_" + "a" * 30, "bob:hun" + "ter2",
           "-----BEGIN " + "PRIVATE KEY-----\nabc\n-----END " + "PRIVATE KEY-----"]


@pytest.mark.parametrize("private", PRIVATE)
def test_private_data_is_removed_everywhere(tmp_path, private):
    private = private if "bob" not in private else f"postgres://{private}@db.example.com"
    record = {"session_id": "a", "input": f"I am {private}.", "output": f"Hello {private}", "data": {private: 1},
              "steps": [{"name": "find", "input": {"who": private}, "output": [private]}], "versions": {"v": private}}
    run = FileSource(lines(tmp_path, [record])).fetch()[0]
    written = json.dumps(private)[1:-1]
    assert written not in run.to_json() and "hunter2" not in run.to_json()
    assert written in FileSource(lines(tmp_path, [record]), redact=None).fetch()[0].to_json()


def test_what_is_not_private_stays(tmp_path):
    text = "Order 10023 on 2026-12-28 at 14:00 was $4,200.50, 3 of 12. Task-force skills. Tokens: 5"
    record = {"session_id": "2026-12-28-001", "input": text, "output": text,
              "steps": [{"type": "model_call", "name": "m", "tokens_in": 5, "tokens_out": 6}]}
    run = FileSource(lines(tmp_path, [record])).fetch()[0]
    assert run.conversations[0].turns[0].input == text and run.total("tokens_in") == 5


def test_the_same_value_keeps_the_same_placeholder_and_rules_can_be_added(tmp_path):
    record = {"session_id": "a", "input": "From a@x.org to b@x.org about Falcon", "output": "a@x.org",
              "steps": [{"name": "t", "input": {"api_key": "hunter2"}, "output": 1}]}
    run = FileSource(lines(tmp_path, [record]), redact=redactor({"project": "Falcon"})).fetch()[0]
    turn = run.conversations[0].turns[0]
    assert turn.input == "From [email 1] to [email 2] about [project 1]" and turn.output == "[email 1]"
    assert turn.steps[0].input == {"api_key": "[secret 1]"}


def evals_file(tmp_path):
    file = tmp_path / "evals.py"
    file.write_text("from agent_evals import AgentSpec\nagent = AgentSpec(start=None)\nsuite = []")
    return str(file)


def finish(text, expected):
    assert "\nexpected: null\n" in text
    return text.replace("expected: null", f"expected: {expected}")


def test_a_production_trace_becomes_a_case_that_runs(tmp_path):
    """The tools replay what they returned, so no mock version of read_sales is needed."""
    trace, out = lines(tmp_path), tmp_path / "cases" / "a.yaml"
    assert main(["draft", str(trace), "--id", "a", "--out", str(out)]) == 0
    assert main(["draft", str(trace), "--id", "a", "--out", str(out)]) == 2      # never over an existing file
    assert main(["validate", str(out)]) == 1                                     # a person has to finish it
    out.write_text(finish(out.read_text(), '{answer: {contains_any: ["not know"]}}'))
    assert main(["validate", str(out)]) == 0
    for result, code in (("fail", 1), ("pass", 0)):        # what the agent did in this trace was right, so the case accepts it
        out.write_text(out.read_text().replace("result: pass", f"result: {result}").replace("result: fail", f"result: {result}"))
        assert main(["validate", str(out), "--target", evals_file(tmp_path)]) == code
    one = load_cases(out)
    assert str(one[0].now) == "2026-12-02 10:00:00" and one[0].input == [["Q3 sales?", "And Q4?"]]

    def act(tools, message, env):
        try:
            return str(tools["read_sales"](quarter=message[:2] if message[0] == "Q" else "Q4"))
        except Exception as error:
            return f"I do not know: {error}"

    report = evaluate(spec(act, tools=[]), one, runs=2)
    assert report.passed, str(report)
    assert [t.output for t in report.cases[0].runs[0].run.conversations[0].turns] == ["4200", "I do not know: timeout"]


def test_a_call_that_was_never_recorded_is_not_blamed_on_the_agent():
    one = case(replay=[{"tool": "lookup", "input": {"a": 1}, "output": 2}])
    report = evaluate(spec(lambda tools, *_: tools["lookup"](a=5), tools=[]), [one], runs=1)
    assert report.kit_broke() and "no call to lookup with this input" in str(report)


def test_a_failed_test_run_becomes_a_case_with_its_data(tmp_path):
    cases = [c for c in suite() if c.name.startswith("move_meeting")]
    evaluate(calendar_agent("forgets_preferences"), cases, runs=1).save(tmp_path / "r.json")
    text = draft(FileSource(tmp_path / "r.json", redact=None).fetch()[0])
    out = tmp_path / "case.yaml"
    text = text.replace("setup:\n", f"setup:\n  now: {cases[0].now}\n")        # the draft asks for it, since the report has no `now`
    out.write_text(finish(text, "{changed: {calendar: [{who: Sam, when: Thu 15:00}], inbox: any, memory: any}}"))
    one = load_cases(out)
    assert one[0].state == cases[0].state | {"inbox": [], "requests": []}
    assert evaluate(calendar_agent(), one, runs=1).passed
    assert evaluate(calendar_agent("forgets_preferences"), one, runs=1).not_passed()
    [played] = play(one[0], calendar_agent())       # the draft has the mistake, and the finished case notices it
    assert played.result == "fail" and "Thu 09:00" in played.reason and not played.problem()


def test_validate_lists_every_problem(tmp_path, capsys):
    good = 'name: {}\nseverity: minor\ntags: [x]\nsource: PM\nsetup: {{now: 2026-12-28 09:00, n: {}}}\ninput: [[hi]]\nexpected: {}\n'
    for file, text in {"a": good.format("a", 1, "{answer: {contains: x}}"), "b": good.format("b", 1, "{path: [{never: nope}]}"),
                       "c": good.format("a", 2, "{answer: {contains: x}}"), "d": good.format("d", 3, ""), "e": "{"}.items():
        (tmp_path / f"{file}.yaml").write_text(text)
    assert main(["validate", str(tmp_path), "--target", "examples.calendar_agent.evals"]) == 1
    out = capsys.readouterr().out
    for text in ("same setup and input", "same name", "names nope", "expected is empty", "e.yaml", "5 cases, 5 problems"):
        assert text in out
    assert main(["validate", "examples/calendar_agent/cases", "--target", "examples.calendar_agent.evals"]) == 0


def test_the_example_in_the_prompt_is_a_valid_case(tmp_path, capsys):
    assert main(["prompt"]) == 0
    text = capsys.readouterr().out
    file = tmp_path / "a.yaml"
    file.write_text(text.split("```yaml\n")[1].split("```")[0], encoding="utf-8")
    one = load_cases(file)
    assert evaluate(calendar_agent(), one, runs=1).passed


def test_people_with_private_ids_are_not_mixed_up(tmp_path):
    phones = "+1 555 010 9999", "+1 555 010 8888"
    source = FileSource(lines(tmp_path, [{"session_id": p, "input": f"I am {i}"} for i, p in enumerate(phones)]))
    shown = [r.id for r in source.fetch()]
    assert len(set(shown)) == 2 and not any("555" in id for id in shown)
    for i, phone in enumerate(phones):
        assert source.get(phone).conversations[0].turns[0].input == source.get(shown[i]).conversations[0].turns[0].input == f"I am {i}"


def test_a_draft_that_needs_data_for_a_mock_is_a_problem(tmp_path, capsys):
    (tmp_path / "evals.py").write_text("from tests.helpers import spec\nagent = spec(lambda *_: 'x')\nsuite = []")
    text = "name: a\nsetup: {now: 2026-12-28 09:00, replay: [{tool: add_note, input: {text: x}, output: saved}]}\n" \
           "input: [[hello]]\nexpected: {answer: {contains: saved}}"
    (tmp_path / "case.yaml").write_text(text)
    assert main(["validate", str(tmp_path / "case.yaml"), "--target", str(tmp_path / "evals.py")]) == 1
    assert "replays add_note, which changes data, so the mock runs instead. Add notes to the setup" in capsys.readouterr().out


def test_the_newest_are_found_even_if_some_have_no_steps(tmp_path):
    days = ("20", True), ("05", True), ("02", False), ("01", True)
    source = FileSource(lines(tmp_path, [{"session_id": day, "time": f"2026-12-{day}T10:00:00Z", "input": "hi", "output": "x",
                                          "steps": [{"name": "t", "input": {}, "output": 1}] * tool} for day, tool in days]))
    assert [r.id for r in source.fetch(limit=2)] == ["05", "20"]
    assert [r.id for r in source.fetch(since="2026-12-15")] == ["20"]


def test_a_draft_leaves_out_a_private_id(tmp_path):
    source = FileSource(lines(tmp_path, [{"session_id": "+1 555 010 9999", "input": "hi"}]))
    run, = source.fetch()
    assert run.id.startswith("id-") and run.id not in draft(run) and "name: draft_case" in draft(run)


def test_one_conversation_can_be_read_from_the_command_line(tmp_path, capsys):
    file = str(lines(tmp_path))
    assert main(["traces", file, "--id", "a"]) == 0
    shown = capsys.readouterr().out
    assert shown.startswith("User:   ") and "read_sales(" in shown and "Agent:  " in shown
    assert main(["traces", file, "--id", "x"]) == 2 and "there is no conversation x" in capsys.readouterr().err
    assert main(["traces", file, "--limit", "0"]) == 2 and "limit must be at least 1" in capsys.readouterr().err


def cleaned(tmp_path, output, **options):
    record = {"session_id": "a", "input": "hi", "output": "hello", "steps": [{"name": "t", "input": {}, "output": output}]}
    return next(FileSource(lines(tmp_path, [record]), **options).fetch()[0].steps()).output


def test_a_rule_adds_to_the_basic_rule_with_the_same_name(tmp_path):
    options = {"redact": redactor({"phone": r"\b\d{10}\b"})}
    assert cleaned(tmp_path, "5551234567 or 555 123 4567", **options) == "[phone 1] or [phone 2]"


@pytest.mark.parametrize("name", ["accessToken", "clientSecret", "userPassword", "X-Api-Key", "api-key", "apiKey", "API_KEY", "passWord",
                                  "Set-Cookie", "secret_key", "AWSSecretAccessKey"])
def test_a_secret_is_found_by_its_name(tmp_path, name):
    assert cleaned(tmp_path, {name: "k-123"}) == {name: "[secret 1]"}
    assert cleaned(tmp_path, json.dumps([{name: "k-123"}])) == json.dumps([{name: "[secret 1]"}])       # JSON as text


def test_names_and_text_that_are_not_secret_stay(tmp_path):
    data = {"tokens_in": 5, "max_tokens": 100, "maxTokens": 100, "tokenCount": 3, "keyboard": "a", "secretary": "b", "key": "c"}
    assert cleaned(tmp_path, data) == data
    for text in ('{"a":1,  "b":[1,2]}', '{"password": broken', "[see note]", "[" * 100_000):
        assert cleaned(tmp_path, text) == text


def test_an_amex_number_with_spaces_is_hidden(tmp_path):
    assert cleaned(tmp_path, "3782 822463 10005 and 3782-822463-10005") == "[card 1] and [card 2]"


def test_a_line_can_contain_a_line_separator_of_unicode(tmp_path):
    text = "one\u2028two\u2029three\u0085four"
    file = tmp_path / "log.jsonl"
    file.write_bytes(json.dumps({"session_id": "a", "input": text}, ensure_ascii=False).encode() + b"\r\n")
    assert FileSource(file).fetch()[0].conversations[0].turns[0].input == text


def test_a_draft_from_a_report_makes_the_same_call_fail(tmp_path):
    def act(tools, message, env):
        said = []
        for given in ({"quarter": "Q3"}, {"year": 2026}, {"quarter": "Q4"}):
            try:
                said.append(str(tools["read_sales"](**given)))
            except ToolError as error:
                said.append(str(error))
        return " / ".join(said)

    first = case(failures=[{"tool": "read_sales", "input": {"quarter": "Q4"}, "error": "timeout"}])
    evaluate(spec(act), [first], runs=1).save(tmp_path / "r.json")
    text = draft(FileSource(tmp_path / "r.json").fetch()[0])
    assert "now:" not in text and "Copy `now` from the setup of the case sales" in text
    out = tmp_path / "case.yaml"
    out.write_text(finish(text, "{answer: {contains: 4200 /}}").replace("setup:\n", "setup:\n  now: 2026-12-28 09:00\n"))
    assert load_cases(out)[0].failures == [{"tool": "read_sales", "input": {"quarter": "Q4"}, "error": "timeout", "times": 1}]
    assert evaluate(spec(act), load_cases(out), runs=1).passed


def test_a_report_of_an_agent_that_did_not_start_can_be_listed(tmp_path, capsys):
    def start(env):
        raise ConnectionError("no key")

    evaluate(AgentSpec(start), [case()], runs=1).save(tmp_path / "r.json")
    assert main(["traces", str(tmp_path / "r.json")]) == 0
    out = capsys.readouterr().out
    assert "0 messages" in out and "no key" in out


def test_a_draft_does_not_hide_a_broken_mock(tmp_path):
    @mock_tool
    def broken(state):
        raise ZeroDivisionError

    def act(tools, message, env):
        try:
            tools["read_sales"]("")
        except ToolError:
            tools["broken"]()

    first = case(failures=[{"tool": "read_sales", "error": "timeout"}])
    report = evaluate(spec(act, tools=[*TOOLS, broken]), [first], runs=1)
    assert report.kit_broke()
    text = draft(report.cases[0].runs[0].run)
    assert "tool: read_sales" in text and "tool: broken" not in text


def test_messages_that_are_data_are_read_as_text(tmp_path, capsys):
    file = lines(tmp_path, [{"session_id": "a", "input": {"text": "Q3?"}, "output": {"total": 4200}, "steps": []},
                            {"session_id": "b", "input": None, "output": 4200},
                            {"session_id": "c", "input": "Q3?", "output": "It failed with 500.",
                             "steps": [{"name": "t", "input": {}, "error": {"code": 500}}]}])
    one, two, three = FileSource(file).fetch()
    assert [(t.input, t.output) for r in (one, two) for t in r.conversations[0].turns] == [
        ('{"text": "Q3?"}', '{"total": 4200}'), ("", "4200")]
    assert score([one, three], [checks.replied])[0].status == "pass"
    assert checks.ungrounded_values(None, three).status == "pass"
    run = json.loads(three.to_json())
    run["conversations"][0]["turns"][0]["output"] = 4200
    assert next(iter(FileSource(lines(tmp_path, [run], "run.jsonl")).fetch())).conversations[0].turns[0].output == "4200"
    assert main(["traces", str(file)]) == 0 and "broke" not in capsys.readouterr().out
    assert main(["traces", str(file), "--id", "a"]) == 0 and 'Agent:  {"total": 4200}' in capsys.readouterr().out


def test_an_unknown_type_of_step_is_named(tmp_path):
    record = {"session_id": "a", "input": "hi", "output": "x", "steps": [{"type": "tool", "name": "delete_account"}]}
    with pytest.raises(ValueError, match="'tool' is not a type of step"):
        FileSource(lines(tmp_path, [record])).fetch()


@pytest.mark.parametrize("text", [
    "PASS" + "WORD=hunter2x", "API" + "_KEY='hunter2x'", "?access_" + "token=hunter2x", "pass" + "word: hunter2x",
    "Authoriz" + "ation: Basic aHVudGVyMng6eA==", "AS" + "IA" + "ABCDEFGHIJKLMNOP", "gh" + "u_" + "a" * 36, "np" + "m_" + "a" * 36,
    "wh" + "sec_" + "a" * 32, "xa" + "pp-1-" + "a" * 30])
def test_more_kinds_of_secrets_are_hidden(tmp_path, text):
    assert "[secret 1]" in (shown := cleaned(tmp_path, text))
    assert not any(part in shown for part in ("hunter2x", "aHVudGVy", "ABCDEFGH", "aaaa"))


@pytest.mark.parametrize("name", ["pwd", "passphrase", "credentials", "awsCredentials"])
def test_more_names_of_secrets(tmp_path, name):
    assert cleaned(tmp_path, {name: "k-123"}) == {name: "[secret 1]"}


@pytest.mark.parametrize("text", ["Your password: ask Sam", "tokens = 5 and max_tokens=100", "if token == x", "a secret: be kind"])
def test_text_about_secrets_stays(tmp_path, text):
    assert cleaned(tmp_path, text) == text


def test_a_long_word_does_not_take_minutes(tmp_path):
    started = time.monotonic()
    assert cleaned(tmp_path, "a" * 200_000) == "a" * 200_000
    assert time.monotonic() - started < 10


def test_a_name_in_a_trace_stays_in_its_comment(tmp_path):
    record = {"session_id": "a", "input": "hi", "output": "x", "steps": [{"name": "t\nsetup: {evil: 1}", "input": {}, "output": 1}]}
    text = draft(FileSource(lines(tmp_path, [record])).fetch()[0])
    assert not any(line.startswith("setup: {evil") for line in text.splitlines())
