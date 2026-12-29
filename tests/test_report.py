"""What a report says about its runs."""

import dataclasses
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from agent_evals import Reply, Report, Result, Suite, ToolError, evaluate
from agent_evals.core.report import CaseResult, RunResult, transcript
from tests.helpers import case, run_once, spec


def result(severity, *statuses, name="a"):
    one = dataclasses.replace(case(), name=name, severity=severity)
    runs = evaluate(spec(lambda *_: "4200"), [one], runs=len(statuses)).cases[0].runs
    return CaseResult(one, [RunResult(r.run, {"check": Result(s, "why")}) for r, s in zip(runs, statuses)])


P, F, E, N = "pass", "fail", "error", "n/a"


@pytest.mark.parametrize("statuses, status, passed", [
    ([P] * 5, "pass", True), ([P] * 4 + [F], "fail", False), ([P] * 4 + [N], "n/a", False), ([P] * 4 + [E], "error", False),
    ([F, E], "fail", False)])
def test_a_case_passes_if_every_run_did(statuses, status, passed):
    report = Report([result("minor", *statuses)])
    assert report.cases[0].status == status and report.passed == passed


def test_the_text_puts_the_worst_first():
    text = str(Report([result("critical", P, name="fine"), result("minor", F, name="small"),
                       result("critical", P, F, name="bad")], skipped={"left_out": "no tools"}))
    assert text.startswith("1 of 3 cases passed\n  execution: 1/3")
    assert text.index("bad   FAIL   1/2 runs passed   critical") < text.index("small   FAIL") < text.index("fine   PASS")
    assert text.index("fine   PASS") < text.index("left_out: no tools")


def test_a_baseline_scenario_that_is_not_set_up_is_listed_and_changes_nothing():
    suite = Suite([case()], unfilled={"other": "needs lookup.ask"})
    run = lambda s: evaluate(spec(lambda *_: "4200"), s, runs=1)
    assert run(suite).passed and "other: needs lookup.ask" in str(run(suite))
    assert "needs lookup.ask" not in str(run(suite.skip("other", reason="no lookups")))
    assert set(suite.unfilled) == {"other"}     # skipping gives a copy


def test_a_report_from_an_older_version_can_be_read():
    report = Report([result("major", P)])
    old = json.loads(report.to_json()) | {"major_pass_rate": 0.8}
    assert Report.from_json(json.dumps(old)) == report


def test_skipping_takes_a_reason_and_a_real_name():
    suite = Suite([case()])
    assert len(suite.skip("sales", reason="not needed")) == 0
    with pytest.raises(ValueError, match="needs a reason"):
        suite.skip("sales", reason=" ")
    with pytest.raises(ValueError, match="no case called"):
        suite.skip("sale", reason="x")


def test_a_case_cannot_be_replaced_by_one_with_the_same_name():
    with pytest.raises(ValueError, match="same name"):
        evaluate(spec(lambda *_: ""), Suite([case()]) + [dataclasses.replace(case(), severity="minor")])


def test_the_report_says_what_the_agent_said():
    changed = case(expected={"changed": {"notes": [{"text": "x"}]}})
    text = str(evaluate(spec(lambda *_: "I saved it."), [changed], runs=2))
    assert text.count("The agent said: 'I saved it.'") == 1


def test_a_transcript_has_everything_that_happened():
    def act(tools, message, env):
        env.handoff("boss", "helper")
        env.model_call("helper", "example-model", tokens_in=1200, tokens_out=30)
        for text in ("x", ""):
            try:
                tools["add_note"](text)
            except ToolError:
                pass
        return Reply("Shall I?\nIt is ready.", "waiting_for_approval")

    result, _ = run_once(act, case({"changed": {"notes": ["x"]}}))
    assert transcript(result.run) == """\
User:   What were the Q3 sales?
        [boss] handed off to helper
        [helper] model call to example-model: 1,200 tokens in, 30 tokens out
        [helper] add_note(text=x) -> saved   (changed notes)
        [helper] add_note(text=) -> failed: the note is empty
Agent:  Shall I?
        It is ready. (waiting for approval)"""


def test_the_cost_is_shown_if_every_run_reported_it():
    def act(tools, message, env):
        env.model_call("helper", "m", cost=0.01)
        return "4200"

    assert "Cost: $0.0200" in str(evaluate(spec(act), [case()], runs=2))
    assert "Cost" not in str(evaluate(spec(lambda *_: "4200"), [case()], runs=1))


def test_a_case_that_was_not_run_says_so():
    report = evaluate(spec(lambda *_: "4200"), [case(), dataclasses.replace(case(), name="other")], runs=1, max_cost=1)
    assert "other   NOT RUN   major" in str(report)


def test_an_earlier_report_survives_if_the_disk_is_full(tmp_path):
    resource = pytest.importorskip("resource")      # not on Windows
    report, file = evaluate(spec(lambda *_: "4200"), [case()], runs=1), tmp_path / "a.json"
    file.write_text("the old report")
    limit = resource.getrlimit(resource.RLIMIT_FSIZE)
    resource.setrlimit(resource.RLIMIT_FSIZE, (100, limit[1]))      # a file cannot get larger than 100 bytes
    try:
        with pytest.raises(OSError):
            report.save(file)
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, limit)
    assert file.read_text() == "the old report" and list(tmp_path.iterdir()) == [file]


@pytest.mark.skipif(os.name == "nt", reason="links and modes work in another way")
def test_saving_keeps_links_and_permissions(tmp_path):
    report, file, link = evaluate(spec(lambda *_: "4200"), [case()], runs=1), tmp_path / "a.json", tmp_path / "link.json"
    file.write_text("old")
    file.chmod(0o640)
    link.symlink_to(file)
    report.save(link)
    assert link.is_symlink() and Report.load(file) == report and file.stat().st_mode & 0o777 == 0o640
    report.save("/dev/null")
    assert not Path("/dev/null").is_file()


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="needs named pipes")
def test_a_report_can_be_written_to_a_pipe(tmp_path):
    report, fifo, read = evaluate(spec(lambda *_: "4200"), [case()], runs=1), tmp_path / "pipe", []
    os.mkfifo(fifo)
    reader = threading.Thread(target=lambda: read.append(fifo.read_text()), daemon=True)
    reader.start()
    report.save(fifo)
    reader.join(5)
    assert Report.from_json(read[0]) == report and list(tmp_path.iterdir()) == [fifo]


@pytest.mark.skipif(not os.path.exists("/dev/stdout"), reason="needs /dev/stdout")
def test_a_report_can_be_written_to_the_output_of_the_command():
    done = subprocess.run([sys.executable, "-m", "agent_evals", "run", "examples.calendar_agent.evals", "--runs", "1", "--out", "/dev/stdout"],
                          capture_output=True, text=True, cwd=Path(__file__).parents[1])
    assert done.returncode == 0 and '"schema_version"' in done.stdout and "cases passed" in done.stdout, done.stderr
