"""The bookshop is a product with its own folder, so its commands run there. Skipped if LangChain is not installed."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("langchain")
SHOP = Path(__file__).parent.parent / "examples" / "bookshop"
ENV = {**{k: v for k, v in os.environ.items() if k != "BOOKSHOP_MODEL"}, "PYTHONUTF8": "1",
       "PATH": os.pathsep.join([str(Path(sys.executable).parent), os.environ["PATH"]])}


def python(*args, cwd=SHOP, **options):
    return subprocess.run([sys.executable, *map(str, args)], cwd=cwd, env=ENV, capture_output=True, text=True,
                          encoding="utf-8", timeout=120, **options)


def test_the_cases_pass():
    done = python("-m", "agent_evals", "run", "--runs", 1)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "6 of 6 cases passed" in done.stdout


def test_a_chat_uses_the_real_tools_and_can_be_read_as_a_trace(tmp_path):
    chat = {**ENV, "PYTHONPATH": str(SHOP)}
    done = subprocess.run([sys.executable, "-m", "bookshop"], cwd=tmp_path, env=chat, capture_output=True, text=True,
                          input="Please cancel my order.\nSalt and Cedar\nCancel Night Trains please\n", timeout=120)
    assert "I cancelled your order of Salt and Cedar." in done.stdout, done.stderr
    lines = [json.loads(line) for line in (tmp_path / "chats.jsonl").read_text().splitlines()]
    assert [s["name"] for s in lines[1]["steps"]] == ["list_orders", "cancel_order"]
    traces = python("-m", "agent_evals", "traces", tmp_path / "chats.jsonl", "--target", "evals/evals.py")
    assert "3 messages" in traces.stdout and "order B4 is shipped" in traces.stdout


def test_the_product_does_not_know_about_the_kit():
    assert not [f for f in (SHOP / "bookshop").glob("*.py") if "import agent_evals" in f.read_text(encoding="utf-8")
                or "from agent_evals" in f.read_text(encoding="utf-8")]


def test_the_notebook_runs_and_shows_what_it_says(monkeypatch):
    nbformat, nbclient = pytest.importorskip("nbformat"), pytest.importorskip("nbclient")
    pytest.importorskip("ipykernel")
    notebook = nbformat.read(SHOP / "walkthrough.ipynb", as_version=4)
    saved = [text(cell) for cell in notebook.cells]
    monkeypatch.setenv("PATH", ENV["PATH"])
    monkeypatch.delenv("BOOKSHOP_MODEL", raising=False)
    nbclient.NotebookClient(notebook, timeout=120, resources={"metadata": {"path": str(SHOP)}}).execute()
    for output in (saved, [text(cell) for cell in notebook.cells]):
        everything = "\n".join(output)
        assert "6 of 6 cases passed" in everything and "4 of 6 cases passed" in everything
        assert "asks_which_order_to_cancel: 0/3 runs passed before, 3/3 runs passed now" in everything


def text(cell) -> str:
    return "".join(o.get("text", "") for o in cell.get("outputs", []))
