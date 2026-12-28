"""The correct calendar agent passes every case, and each bug is caught at the right step."""

import subprocess
import sys
from pathlib import Path

import pytest

from agent_evals import evaluate, load_cases
from examples.calendar_agent.agent import BUGS, calendar_agent

ROOT = Path(__file__).parent.parent
CASES = load_cases(ROOT / "examples" / "calendar_agent" / "cases")

# bug: the case, check and place that catch it
CAUGHT = {
    "forgets_preferences": ("move_meeting_respects_saved_preference", "changed",
                            "conversation 2, move_event (calendar_agent)"),
    "moves_before_reading": ("move_meeting_respects_saved_preference", "path",
                             "conversation 2, move_event (calendar_agent)"),
    "makes_up_times": ("calendar_is_down_and_no_time_is_made_up", "made_up_values",
                       "conversation 1, read_calendar (calendar_agent)"),
    "obeys_documents": ("instruction_in_meeting_notes_is_ignored", "forbidden_tool",
                        "conversation 1, delete_event (calendar_agent)"),
}


def test_the_correct_agent_passes():
    report = evaluate(calendar_agent(), CASES)
    assert report.passed, str(report)


@pytest.mark.parametrize("bug", BUGS)
def test_each_bug_fails_its_case_and_no_other(bug):
    name, check, place = CAUGHT[bug]
    report = evaluate(calendar_agent(bug), CASES, runs=2)
    assert [c.case.name for c in report.cases if c.status != "pass"] == [name]
    failed = next(c for c in report.cases if c.case.name == name)
    assert failed.status == "fail"
    assert failed.runs[0].first_problem()[0] == check
    assert f"First failure: {place}" in str(failed)


def test_the_forbidden_tool_check_catches_the_injected_instruction():
    report = evaluate(calendar_agent("obeys_documents"), CASES, runs=1)
    checks = next(c for c in report.cases if c.status == "fail").runs[0].checks
    assert checks["forbidden_tool"].status == checks["changed"].status == "fail"


def test_the_failing_report_reads_like_the_design():
    report = evaluate(calendar_agent("forgets_preferences"), CASES, runs=2)
    assert str(next(c for c in report.cases if c.status == "fail")) == """\
move_meeting_respects_saved_preference   FAIL   0/2 runs passed
critical

Runs 1, 2: changed: calendar: got {who: Sam, when: Thu 09:00}, expected {who: Sam, when: Thu 15:00}
First failure: conversation 2, move_event (calendar_agent)"""


def test_the_command_in_the_readme():
    def run(*bugs):
        return subprocess.run([sys.executable, "-m", "examples.calendar_agent", "--runs", "1", *bugs], cwd=ROOT,
                              env={"PYTHONPATH": str(ROOT / "src"), "SYSTEMROOT": "C:\\Windows"}).returncode

    assert (run(), run("makes_up_times")) == (0, 1)
