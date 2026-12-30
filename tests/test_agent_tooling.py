"""What a coding agent uses to write cases: the instructions, the prompt, the schema and output that a program can read."""

import json
from pathlib import Path

import jsonschema
import pytest
import yaml

from agent_evals import CaseError
from agent_evals.cli import instructions, main
from agent_evals.core import cases
from agent_evals.core.cases import Loader, read_case, read_yaml
from agent_evals.schema import case_schema
from tests.test_docs import blocks

ROOT = Path(__file__).parents[1]
PROMPT = (ROOT / "src/agent_evals/prompt.md").read_text(encoding="utf-8")
CASES = [f for folder in ("examples", "src/agent_evals/starter") for f in sorted((ROOT / folder).rglob("cases/*.yaml"))]
GOOD = """
name: a
setup: {now: 2026-12-28 09:00, orders: {A17: {status: open}}}
input: [[hi]]
expected: {answer: {contains: x}}
"""
BAD = {
    "name: ''": "name: a", "severity: high\nname: a": "name: a", "nam: a": "name: a", "tags: safety\nname: a": "name: a",
    "input: [hi]": "input: [[hi]]", "input: []": "input: [[hi]]", "expected: {}": "expected: {answer: {contains: x}}",
    "expected: {answers: {}}": "expected: {answer: {contains: x}}", "expected: {answer: {contains: 200}}": "expected: {answer: {contains: x}}",
    "expected: {answer: {contains: []}}": "expected: {answer: {contains: x}}", "expected: {answer: {bullets: 0}}": "expected: {answer: {contains: x}}",
    "expected: {path: [{call: a, never: b}]}": "expected: {answer: {contains: x}}",
    "expected: {turns: [{message: 1}]}": "expected: {answer: {contains: x}}",
    "expected: {turns: [{message: 1, answer: {grounded_values: true}}]}": "expected: {answer: {contains: x}}",
    "setup: {now: 2026-12-28 09:00, failures: [{tool: a}]}": "setup: {now: 2026-12-28 09:00, orders: {A17: {status: open}}}",
    "setup: {now: 2026-12-28 09:00, replay: [{tool: a}]}": "setup: {now: 2026-12-28 09:00, orders: {A17: {status: open}}}",
    "examples: [{result: good, replies: [{text: x}]}]\nname: a": "name: a", "examples: [{result: pass, replies: [{text: 1}]}]\nname: a": "name: a",
}


def fits(data) -> bool:
    return jsonschema.Draft7Validator(case_schema()).is_valid(data)


def test_the_schema_is_valid_and_can_be_printed(capsys):
    jsonschema.Draft7Validator.check_schema(case_schema())
    assert main(["schema"]) == 0 and json.loads(capsys.readouterr().out) == case_schema()


@pytest.mark.parametrize("file", [f for f in CASES if f.name != "setup.yaml"], ids=lambda f: f.stem)
def test_the_schema_accepts_every_sample(file):
    jsonschema.validate(read_yaml(file), case_schema())


@pytest.mark.parametrize("bad", BAD)
def test_the_schema_and_the_loader_reject_the_same_mistakes(bad):
    assert fits(yaml.load(GOOD, Loader=Loader)) and fits([yaml.load(GOOD, Loader=Loader)])
    data = yaml.load(GOOD.replace(BAD[bad], bad, 1), Loader=Loader)
    assert not fits(data) and not fits([data])
    with pytest.raises(CaseError):
        read_case(data, {})


def test_the_schema_has_the_same_fields_as_the_loader():
    case = case_schema()["definitions"]["case"]["properties"]
    expected, example = case["expected"]["properties"], case["examples"]["items"]["properties"]
    turn, reply = expected["turns"]["items"]["properties"], example["replies"]["items"]["properties"]
    assert set(case) == {f.name for f in cases.fields(cases.Case) if f.init}
    assert set(case["setup"]["properties"]) == set(cases.SETTINGS)
    assert set(case["setup"]["properties"]["failures"]["items"]["properties"]) == cases.FAILURE_KEYS
    assert set(expected["answer"]["properties"]) == cases.ANSWER_KEYS and set(turn) == cases.TURN_KEYS
    assert set(example) == cases.EXAMPLE_KEYS and set(reply) == cases.REPLY_KEYS
    assert set(reply["calls"]["items"]["properties"]) == cases.CALL_KEYS


def test_the_prompt_has_every_field():
    fields = {f.name for f in cases.fields(cases.Case) if f.init}
    for name in fields | set(cases.SETTINGS) | cases.FAILURE_KEYS | cases.ANSWER_KEYS | cases.TURN_KEYS | cases.EXAMPLE_KEYS | cases.REPLY_KEYS:
        assert name in PROMPT, name


def test_the_case_in_the_prompt_works(tmp_path, capsys):
    [text] = blocks(PROMPT, "yaml")
    (tmp_path / "a.yaml").write_text(text, encoding="utf-8")
    assert main(["validate", str(tmp_path), "--target", "examples.calendar_agent.evals", "--examples"]) == 0
    out = capsys.readouterr().out
    assert "example 1: pass" in out and "example 2: fail, changed: inbox: expected" in out and "2 examples, 0 problems" in out


def test_the_prompt_finds_the_agent_and_shows_the_data(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["prompt"]) == 0 and "## This Agent" not in capsys.readouterr().out
    main(["init"])
    evals = tmp_path / "evals/evals.py"
    evals.write_text(evals.read_text() + '''
from agent_evals import Result
def is_polite(case, run):
    """The reply has no insults."""
    return Result("pass")
checks = [is_polite]
''')
    capsys.readouterr()
    assert main(["prompt"]) == 0
    out = capsys.readouterr().out
    assert "- `find_order(order: str)`: Look up an order." in out and "- `is_polite`: The reply has no insults." in out
    assert "- `orders`: `{A17: {item: lamp, arrives: January 3}}`" in out and "`agent-evals validate evals/drafts`" in out
    assert "They are in `evals/evals.py`" in out and "No case has data yet" not in out
    for file in (tmp_path / "evals/cases").glob("*.yaml"):
        file.unlink()
    assert main(["prompt"]) == 0 and "No case has data yet, so read the mock tools" in capsys.readouterr().out
    evals.write_text("import no_such_package")
    assert main(["prompt"]) == 0        # the format still helps
    shown = capsys.readouterr()
    assert "## All the Fields" in shown.out and "evals/evals.py does not load" in shown.err
    assert main(["prompt", "--target", "evals/evals.py"]) == 2


def test_init_writes_instructions_for_a_coding_agent(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["init", "evals/support"]) == 0 and "evals/support/AGENTS.md" in capsys.readouterr().out
    text = (tmp_path / "evals/support/AGENTS.md").read_text(encoding="utf-8")
    assert "agent-evals prompt --target evals/support/evals.py" in text and "FOLDER" not in text
    assert (tmp_path / "evals/support/CLAUDE.md").read_text() == "@AGENTS.md\n"


@pytest.mark.parametrize("product", ["bookshop", "listing_scout"])
def test_the_samples_have_the_same_instructions_as_init_writes(product):
    for name, text in instructions(Path("evals")).items():
        assert (ROOT / "examples" / product / "evals" / name).read_text(encoding="utf-8") == text


def test_validate_as_json(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    main(["init"])
    capsys.readouterr()
    assert main(["validate", "--json"]) == 0
    found = json.loads(capsys.readouterr().out)
    assert found["ok"] and found["cases"] == 3 and found["problems"] == found["notes"] == [] and len(found["examples"]) == 6
    assert {"file": str(Path("evals/cases/order_arrives.yaml")), "case": "says_when_an_order_arrives", "number": 1, "expected": "pass",
            "result": "pass", "reason": ""} in found["examples"]
    file = tmp_path / "evals/cases/order_arrives.yaml"
    file.write_text(file.read_text().replace("call: find_order", "call: find_ordr"))
    assert main(["validate", "--json"]) == 1
    shown = capsys.readouterr()
    [problem] = json.loads(shown.out)["problems"]
    assert problem["file"].endswith("order_arrives.yaml") and problem["case"] == "says_when_an_order_arrives"
    assert "find_ordr" in problem["message"] and not shown.err
    (tmp_path / "evals/evals.py").write_text("import no_such_package")
    assert main(["validate", "--json"]) == 0
    assert "not compared with the agent" in json.loads(capsys.readouterr().out)["notes"][0]


def test_a_draft_cannot_repeat_a_case(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    main(["init"])
    (tmp_path / "evals/drafts").mkdir()
    text = (tmp_path / "evals/cases/order_arrives.yaml").read_text()
    draft = tmp_path / "evals/drafts/a.yaml"
    draft.write_text(text)
    capsys.readouterr()
    assert main(["validate", "evals/drafts"]) == 1
    assert "has the same name as 'says_when_an_order_arrives', which evals/evals.py already has" in capsys.readouterr().out.replace("\\", "/")
    draft.write_text(text.replace("name: says", "name: tells").replace("order A17 arrive?", "my lamp A17 arrive?"))
    assert main(["validate", "evals/drafts"]) == 0


def test_only_the_cases_that_did_not_pass_run_again(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    main(["init"])
    evals, report = tmp_path / "evals/evals.py", "evals/reports/a.json"
    code = evals.read_text()
    evals.write_text(code.replace("I could not look up order {order}: {error}.", "All is well."))
    assert main(["run", "--runs", "1", "--out", report]) == 1
    evals.write_text(code)
    capsys.readouterr()
    assert main(["run", "--runs", "1", "--failed", report, "--out", "evals/reports/b.json"]) == 0
    assert "2 of 2 cases passed. Only admits_that_the_lookup_failed, admits_that_an_order_does_not_exist was run" in capsys.readouterr().out
    assert main(["run", "--failed", "evals/reports/b.json"]) == 2 and "every case in" in capsys.readouterr().err
    (tmp_path / "evals/cases/lookup_is_down.yaml").unlink()
    assert main(["run", "--runs", "1", "--failed", report]) == 0
    assert "admits_that_the_lookup_failed did not pass in" in capsys.readouterr().err
    (tmp_path / "evals/cases/order_does_not_exist.yaml").unlink()
    assert main(["run", "--failed", report]) == 2 and "exist now" in capsys.readouterr().err
