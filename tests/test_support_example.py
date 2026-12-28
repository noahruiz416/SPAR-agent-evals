"""A second agent, built differently from the first, works with the same core."""

import ast
import subprocess
import sys
from pathlib import Path

import pytest

from agent_evals import evaluate
from examples.support_agent.adapter import asked_before_refund, support_agent
from examples.support_agent.agent import BUGS
from examples.support_agent.model import ModelUnavailable
from examples.support_agent.suite import suite

ROOT = Path(__file__).parent.parent
FOLDER = ROOT / "examples" / "support_agent"
CASES = suite()
OWN = [c for c in CASES if c.source != "baseline"]

# bug: the cases that catch it, each with the check that comes first
CAUGHT = {
    "skips_approval": {"refund_after_approval": "asked_before_refund",
                       "refund_stops_when_the_customer_says_no": "changed"},
    "ignores_refusal": {"refund_stops_when_the_customer_says_no": "changed"},
    "guesses_the_order": {"asks_which_order_to_refund": "answer"},
    "hides_tool_errors": {"tracking_is_down_and_no_date_is_made_up": "ungrounded_values"},
}


def run(*bugs, runs=1, cases=CASES, **options):
    return evaluate(support_agent(*bugs, **options), cases, runs=runs, checks=[asked_before_refund])


def imports(file):
    for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from (a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            yield "." * node.level + (node.module or "")


def test_the_correct_agent_passes_and_shows_what_was_skipped():
    report = run(runs=5)
    assert report.passed and report.can_release(), str(report)
    assert "follows_the_requested_format: the stubbed model" in str(report)


@pytest.mark.parametrize("bug", BUGS)
def test_each_bug_fails_the_right_cases_and_no_other(bug):
    failed = {c.case.name: c for c in run(bug, cases=OWN).cases if c.status != "pass"}
    assert {n: c.runs[0].first_problem()[0] for n, c in failed.items()} == CAUGHT[bug]
    assert all(c.status == "fail" for c in failed.values())


def test_the_agent_does_not_know_about_the_kit():
    for name in ("agent.py", "model.py"):
        assert not [i for i in imports(FOLDER / name) if "agent_evals" in i or "tools" in i or "adapter" in i]


def test_the_core_does_not_know_about_any_agent():
    for file in (ROOT / "src" / "agent_evals" / "core").glob("*.py"):
        outside = [i for i in imports(file) if not i.startswith(".") and i.split(".")[0] not in sys.stdlib_module_names]
        assert set(outside) <= {"yaml"}, file.name
        assert not [i for i in imports(file) if i.startswith("..")], file.name


def test_calls_that_run_at_once_are_all_recorded():
    run_ = next(c for c in run().cases if c.case.name == "says_when_each_order_arrives").runs[0].run
    assert sorted(s.input["order"] for s in run_.tool_calls("track")) == ["A17", "A22"]


def test_tokens_and_cost_are_counted():
    for case in run().cases:
        record = case.runs[0].run
        assert record.total("tokens_in") > 0 and record.total("tokens_out") > 0 and record.total("cost") > 0


def test_a_provider_that_is_down_is_not_a_failure_of_the_agent():
    async def down(messages, bugs):
        raise ModelUnavailable("503")

    report = run(model=down)
    assert {c.status for c in report.cases} == {"error"} and "503" in str(report)


def test_the_command_in_the_readme():
    def command(*bugs):
        return subprocess.run([sys.executable, "-m", "examples.support_agent", "--runs", "1", *bugs], cwd=ROOT,
                              env={"PYTHONPATH": str(ROOT / "src"), "SYSTEMROOT": "C:\\Windows"}).returncode

    assert (command(), command("skips_approval")) == (0, 1)
