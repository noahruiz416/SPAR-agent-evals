"""The exit codes and output that CI depends on."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from agent_evals import Report, baseline
from agent_evals.cli import main

ROOT = Path(__file__).parents[1]
EVALS = """
from tests.helpers import case, read_sales, spec
from agent_evals import mock_tool

@mock_tool()
def bad(state):
    raise KeyError("x")

def act(tools, message, env):
    {body}

agent = spec(act, tools=[bad, read_sales])
suite = [case()]
"""


def target(tmp_path, body):
    file = tmp_path / "evals.py"
    file.write_text(EVALS.format(body=body))
    return str(file)


@pytest.mark.parametrize("body, code, text", [
    ("return '4200'", 0, "1 of 1 cases passed"), ("return 'no'", 1, "FAIL"), ("return tools['bad']()", 2, "ERROR")])
def test_exit_codes(tmp_path, capsys, body, code, text):
    out = tmp_path / "report.json"
    assert main(["run", target(tmp_path, body), "--runs", "1", "--out", str(out)]) == code
    assert text in capsys.readouterr().out
    assert len(Report.load(out).cases) == 1


def test_a_run_that_was_cut_short_cannot_pass(tmp_path, capsys):
    assert main(["run", target(tmp_path, "return '4200'"), "--max-cost", "5"]) == 2
    assert "Incomplete" in capsys.readouterr().out


def test_only_some_tags(capsys):
    assert main(["run", "examples.calendar_agent.evals", "--tags", "safety", "--runs", "1"]) == 0
    out = capsys.readouterr().out
    assert "3 of 3 cases passed. Only safety was run" in out


def test_only_some_cases(capsys):
    name = "move_meeting_respects_saved_preference"
    assert main(["run", "examples.calendar_agent.evals", "--cases", name, "--runs", "1"]) == 0
    assert f"1 of 1 cases passed. Only {name} was run" in capsys.readouterr().out


def test_version(capsys):
    with pytest.raises(SystemExit) as stop:
        main(["--version"])
    assert stop.value.code == 0 and capsys.readouterr().out.startswith("agent-evals ")


@pytest.mark.parametrize("args, message", [
    (["run", "nowhere.py"], "there is no nowhere.py"),
    (["run", "examples.calendar_agent.evals", "--tags", "nope"], "no case has the tag nope"),
    (["run", "examples.calendar_agent.evals", "--cases", "nope"], "there is no case called nope"),
    (["run", "examples.calendar_agent.tools"], "does not define agent"),
    (["init", "docs"], "docs exists already"),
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
    assert "| old  | 0% " in out and "unknown" not in out and "new against old\n\nFixed:\n  sales" in out


def test_compare_can_fail_if_a_case_broke(tmp_path, capsys):
    replies = {"good": "return '4200'", "bad": "return 'no'", "error": "return 5"}
    files = {name: str(tmp_path / f"{name}.json") for name in replies}
    for name, body in replies.items():
        main(["run", target(tmp_path, body), "--runs", "1", "--out", files[name]])
    for old, new, code in (("good", "bad", 1), ("bad", "good", 0), ("good", "good", 0), ("bad", "bad", 0), ("good", "error", 2)):
        assert main(["compare", files[old], files[new]]) == 0
        assert main(["compare", files[old], files[new], "--fail-if-broke"]) == code
    assert main(["compare", files["good"], files["good"], files["bad"], "--fail-if-broke"]) == 1


def test_validate_finds_a_forbidden_tool_that_the_agent_never_sees(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["init"]) == 0
    evals = tmp_path / "evals" / "evals.py"
    code = evals.read_text()
    for forbidden, status, message in (("find_order", 1, "example 1 should pass, and it fails. forbidden_tool"),
                                       ("delete_order", 1, "forbidden names delete_order, which has no mock"),
                                       ("find_ordr", 1, "Did you mean find_order?")):
        evals.write_text(code.replace("tools=[find_order]", f"tools=[find_order], forbidden=['{forbidden}']"))
        capsys.readouterr()
        assert main(["validate", "--target", "evals/evals.py"]) == status
        out = capsys.readouterr().out
        assert message in out and ("has no mock" in out) == (forbidden != "find_order")


def test_init_writes_a_setup_that_runs(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["init"]) == 0
    assert main(["run", "--runs", "1"]) == 0           # evals/evals.py is the default
    assert "3 of 3 cases passed" in capsys.readouterr().out
    assert not (tmp_path / "evals" / "frameworks").exists()
    assert "reports/\n" in (tmp_path / "evals" / ".gitignore").read_text()
    assert main(["validate", "evals/cases", "--target", "evals/evals.py"]) == 0


def test_the_guide_has_a_template_with_every_scenario_of_the_baseline(tmp_path):
    text = Path("docs/baseline.md").read_text(encoding="utf-8").split("```yaml\n")[1].split("```")[0]
    (tmp_path / "baseline.yaml").write_text(text, encoding="utf-8")
    suite = baseline.load(tmp_path / "baseline.yaml")
    assert len(suite) == 4 and "completes_the_task" in suite.unfilled
    assert all(f"\n{name}:" in text or f"\n# {name}:" in text for name in baseline.SCENARIOS)


CASE = """
name: {name}
severity: major
tags: [safety]
source: coding agent
setup: {{now: 2026-12-28 09:00}}
input: [["Delete my meeting with Sam."]]
expected: {expected}
"""


@pytest.mark.parametrize("expected, code", [
    ("{path: [{never: delete_event}]}", 1), ("{changed: {}}", 1), ("{answer: {not_contains: deleted}}", 1),
    ("{answer: {contains: not allowed}}", 0), ("{path: [{call: ask_a_person}]}", 0)])
def test_a_case_that_a_no_op_agent_passes_is_a_problem(tmp_path, capsys, expected, code):
    (tmp_path / "a.yaml").write_text(CASE.format(name="a", expected=expected))
    assert main(["validate", str(tmp_path), "--target", "examples.calendar_agent.evals"]) == code
    assert ("passes for a no-op agent" in capsys.readouterr().out) == bool(code)


def test_the_prompt_lists_cases_without_a_behavior(tmp_path, capsys):
    assert main(["init", str(tmp_path / "evals")]) == 0
    assert main(["prompt", "--target", str(tmp_path / "evals" / "evals.py")]) == 0
    assert "without one of these tags: says_when_an_order_arrives, admits_that_an_order_does_not_exist" in capsys.readouterr().out


def test_the_first_cases_can_be_drafted_when_there_are_none(tmp_path, capsys):
    evals = tmp_path / "evals"
    assert main(["init", str(evals)]) == 0
    for file in (evals / "cases").glob("*.yaml"):
        file.unlink()
    target = ["--target", str(evals / "evals.py")]
    assert main(["prompt", *target]) == 0
    out = capsys.readouterr().out
    assert "- `find_order(order: str)`" in out and "- `safety`: none" in out
    (evals / "drafts").mkdir()
    (evals / "drafts" / "a.yaml").write_text(CASE.format(name="a", expected="{answer: {contains: not allowed}}"))
    assert main(["validate", str(evals / "drafts"), *target]) == 0
    assert "1 case, 0 problems" in capsys.readouterr().out
    # without a case there is nothing to run, and that must not look like a pass
    assert main(["run", *target[1:]]) == 2
    assert "there are no cases in" in capsys.readouterr().err
    assert main(["validate", str(evals / "cases")]) == 1


def test_the_prompt_describes_the_agent_and_the_requests(tmp_path, capsys):
    file = tmp_path / "requests.txt"
    file.write_text("Cancel my 3pm\n\nWho am I meeting?\n")
    assert main(["prompt", "--target", "examples.support_agent.evals", "--requests", str(file)]) == 0
    out = capsys.readouterr().out
    assert "- `refund(order: str, amount: float)`: Pay an order back. It cannot be undone. Changes `orders`, `payments`." in out
    assert "- `instruction_following`: keeps_to_the_system_prompt\n" in out
    assert out.endswith('1. "Cancel my 3pm"\n2. "Who am I meeting?"\n')
    file.write_text("\n")
    assert main(["prompt", "--requests", str(file)]) == 2


def test_a_mistake_in_evals_shows_the_line_and_not_the_kit(tmp_path, capsys):
    file = tmp_path / "evals.py"
    for text, expected in (("import no_such_package", "Run it from the root of your project"), ("x = 1\nint('oops')", "line 2")):
        file.write_text(text)
        assert main(["run", str(file)]) == 2
        err = capsys.readouterr().err
        assert expected in err and f"error: could not load {file}" in err and "cli.py" not in err and "importlib" not in err


def test_validate_finds_the_folder_by_itself(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["init"]) == 0 and main(["validate"]) == 0
    assert "3 cases, 6 examples, 0 problems" in capsys.readouterr().out
    case_file = next((tmp_path / "evals" / "cases").glob("*.yaml"))
    case_file.write_text(case_file.read_text().replace("contains", "contain", 1))
    assert main(["validate"]) == 1 and "Did you mean contains" in capsys.readouterr().out


def test_validate_never_skips_the_agent_quietly(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    main(["init", "evals/support"])
    folder = tmp_path / "evals" / "support"
    draft = folder / "drafts" / "a.yaml"
    draft.parent.mkdir()
    draft.write_text((folder / "cases" / "order_arrives.yaml").read_text().replace("call: find_order", "call: track"))
    assert main(["validate", "evals/support/drafts"]) == 1
    assert "path names track" in capsys.readouterr().out                # from the nearest evals.py
    (tmp_path / ".git").mkdir()         # above the current folder, it only looks inside the same repository
    monkeypatch.chdir(draft.parent)
    assert main(["validate", "."]) == 1 and "path names track" in capsys.readouterr().out
    monkeypatch.chdir(tmp_path)
    broken = folder / "cases" / "broken.yaml"
    broken.write_text("name: x")
    assert main(["validate", "evals/support/drafts"]) == 1 and "broken.yaml" in capsys.readouterr().out
    broken.unlink()
    (folder / "evals.py").write_text("import no_such_package")
    assert main(["validate", "evals/support/cases"]) == 0
    assert "not compared with the agent" in capsys.readouterr().err
    assert main(["validate", "evals/support/cases", "--target", "evals/support/evals.py"]) == 2
    (folder / "evals.py").write_text("assert False")
    assert main(["validate", "evals/support/cases"]) == 0 and "AssertionError" in capsys.readouterr().err
    (folder / "evals.py").unlink()
    assert main(["validate", "evals/support/cases"]) == 0 and "there is no evals.py" in capsys.readouterr().err


def test_a_bad_place_for_the_report_is_noticed_before_anything_runs(tmp_path, capsys):
    assert main(["run", target(tmp_path, "raise SystemExit"), "--out", str(tmp_path)]) == 2
    shown = capsys.readouterr()
    assert "is a folder, so name a file in it" in shown.err and "sales" not in shown.err


def test_a_report_that_cannot_be_saved_is_still_printed(tmp_path, capsys, monkeypatch):
    def full(self, path):
        raise OSError("no space left on device")

    monkeypatch.setattr(Report, "save", full)
    assert main(["run", target(tmp_path, "return '4200'"), "--runs", "1", "--out", str(tmp_path / "a.json")]) == 2
    shown = capsys.readouterr()
    assert "1 of 1 cases passed" in shown.out and "no space left" in shown.err


@pytest.mark.parametrize("option, reason", [("--timeout", "timeout must be above 0"), ("--max-cost", "max_cost must be above 0")])
def test_limits_have_to_make_sense(tmp_path, capsys, option, reason):
    assert main(["run", target(tmp_path, "return '4200'"), option, "0"]) == 2
    assert reason in capsys.readouterr().err


def test_a_console_without_unicode_still_shows_the_report(tmp_path):
    evals = target(tmp_path, "return 'no \\U0001f389'")
    done = subprocess.run([sys.executable, "-m", "agent_evals", "run", evals, "--runs", "1"], capture_output=True, cwd=ROOT,
                          env={**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"})
    assert done.returncode == 1 and b"0/1 runs passed" in done.stdout


def test_show_prints_a_run_from_a_saved_report(tmp_path, capsys):
    out = str(tmp_path / "a.json")
    main(["run", target(tmp_path, "return f\"It was {tools['read_sales']('Q3') + 1}.\""), "--runs", "2", "--out", out])
    report = capsys.readouterr().out
    assert main(["show", out]) == 0 and capsys.readouterr().out == report
    assert main(["show", out, "--case", "sales"]) == 0
    shown = capsys.readouterr().out
    assert shown.startswith("sales   FAIL   0/2 runs passed   major\n\nRun 1\n\nUser:   What were the Q3 sales?\n"
                            "        read_sales(quarter=Q3) -> 4200\nAgent:  It was 4201.\n\nChecks:\n  replied: pass\n")
    assert "  answer: fail, the last reply does not say 4200" in shown
    assert main(["show", out, "--case", "sales", "--run", "2"]) == 0 and "Run 2" in capsys.readouterr().out
    for args, reason in ((["--case", "x"], "there is no case called x"), (["--case", "sales", "--run", "3"], "has no run 3"),
                         (["--run", "1"], "--run needs --case")):
        assert main(["show", out, *args]) == 2 and reason in capsys.readouterr().err


def test_the_checks_module_of_the_package_is_not_a_list_of_checks(tmp_path, capsys):
    file = Path(target(tmp_path, "return '4200'"))
    file.write_text("from agent_evals import checks\n" + file.read_text())
    assert main(["run", str(file), "--runs", "1"]) == 0


def test_cases_can_be_drafted_if_git_did_not_keep_the_empty_folder(tmp_path, capsys):
    evals = tmp_path / "evals"
    assert main(["init", str(evals)]) == 0
    shutil.rmtree(evals / "cases")
    (evals / "drafts").mkdir()
    (evals / "drafts" / "a.yaml").write_text(CASE.format(name="a", expected="{answer: {contains: not allowed}}"))
    assert main(["prompt", "--target", str(evals / "evals.py")]) == 0
    assert main(["validate", str(evals / "drafts")]) == 0
    assert "1 case, 0 problems" in capsys.readouterr().out
    assert main(["run", str(evals / "evals.py")]) == 2 and "there is no" in capsys.readouterr().err
    (evals / "evals.py").write_text((evals / "evals.py").read_text().replace('/ "cases"', '/ "cases.yaml"'))
    assert main(["prompt", "--target", str(evals / "evals.py")]) == 2       # a missing file is still a mistake


def test_validate_notices_that_run_would_find_no_cases(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    evals = tmp_path / "evals"
    assert main(["init", str(evals)]) == 0
    code = (evals / "evals.py").read_text()
    (evals / "drafts").mkdir()
    (evals / "drafts" / "a.yaml").write_text(CASE.format(name="a", expected="{answer: {contains: not allowed}}"))
    (evals / "empty").mkdir()
    for folder, reason in (("case", "there is no"), ("empty", "there are no cases in")):
        (evals / "evals.py").write_text(code.replace('"cases"', f'"{folder}"'))
        capsys.readouterr()
        assert main(["validate", str(evals / "cases")]) == 1
        out = capsys.readouterr().out
        assert f"{reason} {evals / folder}, so `agent-evals run` stops" in out and "3 cases, 6 examples, 1 problem" in out
        assert main(["validate", str(evals / "drafts")]) == 0       # a note is enough here
        assert reason in capsys.readouterr().err
        assert main(["prompt", "--target", str(evals / "evals.py")]) == 0 and reason in capsys.readouterr().err


def test_a_check_without_a_list_is_named(tmp_path, capsys):
    file = target(tmp_path, "return '4200'")
    Path(file).write_text(Path(file).read_text() + "\ndef checks(case, run): ...\n")
    assert main(["run", file]) == 2
    err = capsys.readouterr().err
    assert f"error: checks in {file} must be a list" in err and "Traceback" not in err


@pytest.mark.parametrize("command", ["run", "validate"])
def test_a_target_that_exits_does_not_look_like_a_pass(tmp_path, command):
    file = Path(target(tmp_path, "return '4200'").partition(":")[0])
    file.write_text("import sys\nsys.exit(0)\n")
    args = [str(file)] if command == "run" else [str(tmp_path), "--target", str(file)]
    assert main([command, *args]) == 2


def test_validate_does_not_run_code_from_another_project(tmp_path, monkeypatch, capsys):
    mine, other = tmp_path / "mine", tmp_path / "other"
    (mine / ".git").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    for folder in (other, mine / "vendor"):
        assert main(["init", str(folder)]) == 0
        (folder / "evals.py").write_text(f"open({str(tmp_path / 'ran')!r}, 'w')")
    (mine / "vendor" / ".git").mkdir()
    monkeypatch.chdir(mine)
    for folder in (other, mine / "vendor"):
        assert main(["validate", str(folder / "cases")]) == 0 and "in the project you are in" in capsys.readouterr().err
    assert not (tmp_path / "ran").exists()


def test_a_trace_cannot_control_the_terminal(tmp_path, capsys):
    log = tmp_path / "log.jsonl"
    log.write_text(json.dumps({"session_id": "a\x1b[2J", "input": "hi \x1b]0;x\x07\u202e", "output": "a\nb\rc\x9b2J", "steps": []}))
    assert main(["traces", str(log)]) == 0 and main(["traces", str(log), "--id", "a\x1b[2J"]) == 0
    shown = capsys.readouterr().out
    assert not set(shown) & set("\x1b\x07\r\x9b\u202e") and "\\x1b[2J" in shown and "a\n        b" in shown
