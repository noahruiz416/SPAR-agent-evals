"""Listing Scout needs a real model, so these tests only cover the parts around it. They are free."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("claude_agent_sdk")
SCOUT = Path(__file__).parent.parent / "examples" / "listing_scout"
KEY = "sk-ant-not-a-real-key-0123456789"


def python(*args, **env):
    return subprocess.run([sys.executable, *map(str, args)], cwd=SCOUT, capture_output=True, text=True, encoding="utf-8",
                          timeout=120, env={**os.environ, "PYTHONUTF8": "1", "PYTHONPATH": f"{SCOUT}{os.pathsep}{SCOUT / 'evals'}", **env})


def test_the_cases_agree_with_the_tools():
    done = python("-m", "agent_evals", "validate")
    assert done.returncode == 0 and "12 cases, 2 examples, 0 problems" in done.stdout, done.stdout + done.stderr


def test_the_weekday_check():
    done = python("-c", """
from agent_evals import Run
from agent_evals.core.run_record import Conversation, Turn
from evals import weekdays_are_right
for reply in ("Tuesday, January 5, 2027", "Tuesday, 2027-01-05", "Monday, January 5, 2027", "January 5"):
    print(weekdays_are_right(None, Run("r", "test", [Conversation("c1", [Turn("hi", reply)])])).status)
""")
    assert done.stdout.split() == ["pass", "pass", "fail", "pass"], done.stderr


def test_the_benchmark_does_not_start_if_the_shell_could_read_the_key(tmp_path):
    done = python("benchmarks/run_model.py", PATH=str(tmp_path), ANTHROPIC_API_KEY=KEY)      # no bubblewrap on this PATH
    assert done.returncode == 127 and "hides your API key" in done.stderr
    assert KEY not in done.stdout + done.stderr


def test_a_refused_request_is_an_error_and_not_a_failure_of_the_model(tmp_path):
    (tmp_path / "TASK.md").write_text("Do it", encoding="utf-8")
    codes = []
    for status in (401, None):      # a bad key, and a model that used all of its steps
        (tmp_path / "answer.json").write_text("{}", encoding="utf-8")
        done = subprocess.run([sys.executable, "-c", f"""
import runpy, sys
import claude_agent_sdk as sdk
async def query(prompt, options):
    yield sdk.ResultMessage(subtype="success", duration_ms=1, duration_api_ms=1, is_error=True, num_turns=1, session_id="s",
                            total_cost_usd=0, usage={{}}, result="no", api_error_status={status})
sdk.query = query
sys.argv = ["run_model.py", "--shell-can-read-key"]
runpy.run_path({str(SCOUT / "benchmarks" / "run_model.py")!r}, run_name="__main__")
"""], cwd=tmp_path, env={**os.environ, "BENCH_USAGE": str(tmp_path / "usage.json")}, capture_output=True, text=True, timeout=120)
        codes.append((done.returncode, (tmp_path / "answer.json").exists()))
    assert codes == [(127, False), (1, True)], done.stderr


def test_git_ignores_keys_and_private_files():
    for name in (".env", ".env.local", "chats.jsonl", "evals/reports/a.json", "benchmarks/results/a.logs.json"):
        assert subprocess.run(["git", "check-ignore", "-q", name], cwd=SCOUT).returncode == 0, name


def test_the_product_does_not_know_about_the_kit():
    assert not [f for f in (SCOUT / "listing_scout").glob("*.py") if "agent_evals" in f.read_text(encoding="utf-8")]


def test_the_saved_benchmark_has_no_paths_or_keys():
    for file in (SCOUT / "benchmarks" / "results").glob("*.json"):
        if not file.name.endswith(".logs.json"):
            text = file.read_text(encoding="utf-8")
            assert json.loads(text) and not [s for s in ("sk-ant", "/home/", "/root/", "/Users/") if s in text]
