"""The exit codes and output that CI depends on."""

import pytest

from agent_evals import Report
from agent_evals.cli import main

EVALS = """
from tests.helpers import case, spec
from agent_evals import fake_tool

@fake_tool()
def bad(state):
    raise KeyError("x")

def act(tools, message, env):
    {body}

agent = spec(act, tools=[bad])
suite = [case()]
"""


def target(tmp_path, body):
    file = tmp_path / "evals.py"
    file.write_text(EVALS.format(body=body))
    return str(file)


@pytest.mark.parametrize("body, code, text", [
    ("return '4200'", 0, "CAN RELEASE"), ("return 'no'", 1, "BLOCKED"), ("return tools['bad']()", 2, "BLOCKED")])
def test_exit_codes(tmp_path, capsys, body, code, text):
    out = tmp_path / "report.json"
    assert main(["run", target(tmp_path, body), "--runs", "1", "--out", str(out)]) == code
    assert text in capsys.readouterr().out
    assert len(Report.load(out).cases) == 1


def test_a_run_that_was_cut_short_cannot_pass(tmp_path, capsys):
    assert main(["run", target(tmp_path, "return '4200'"), "--max-cost", "5"]) == 1
    assert "Cut short" in capsys.readouterr().out


def test_only_some_tags(capsys):
    assert main(["run", "examples.calendar_agent.evals", "--tags", "safety", "--runs", "1"]) == 0
    out = capsys.readouterr().out
    assert "PASSED, only the cases with safety\n3 of 3" in out and "CAN RELEASE" not in out


@pytest.mark.parametrize("args, message", [
    (["run", "nowhere.py"], "there is no nowhere.py"),
    (["run", "examples.calendar_agent.evals", "--tags", "nope"], "no case has the tag nope"),
    (["run", "examples.calendar_agent.tools"], "does not define agent"),
    (["compare", "a.json"], "at least two"),
    (["compare", "a.json", "b.json"], "a.json"),
])
def test_mistakes_exit_with_2(capsys, args, message):
    assert main(args) == 2
    assert message in capsys.readouterr().err


def test_compare(tmp_path, capsys):
    for name, bug in (("old", "'no'"), ("new", "'4200'")):
        main(["run", target(tmp_path, f"return {bug}"), "--runs", "2", "--out", str(tmp_path / f"{name}.json")])
    capsys.readouterr()
    assert main(["compare", str(tmp_path / "old.json"), str(tmp_path / "new.json")]) == 0
    out = capsys.readouterr().out
    assert "| old | 0% |" in out and "new against old\n\nFixed:\n  sales" in out
