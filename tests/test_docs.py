"""The docs show real output, and their links and examples work."""

import json
import re
import sys
from pathlib import Path

import pytest
import yaml

from agent_evals import Case, __version__, evaluate
from agent_evals.baseline import BEHAVIORS, TEMPLATES
from agent_evals.cli import build_parser, main
from agent_evals.core.cases import Loader
from examples.calendar_agent.agent import calendar_agent
from examples.calendar_agent.suite import suite as calendar_suite

ROOT = Path(__file__).parents[1]
README, GUIDE, COMMANDS = ((ROOT / name).read_text(encoding="utf-8")
                           for name in ("README.md", "docs/getting-started.md", "docs/commands.md"))
DOCS = [ROOT / "README.md", ROOT / "AGENTS.md", ROOT / "CHANGELOG.md", *sorted((ROOT / "docs").glob("*.md")),
        *sorted((ROOT / ".github").glob("*.md")), ROOT / "examples/bookshop/README.md", ROOT / "examples/bookshop/walkthrough.ipynb",
        ROOT / "examples/listing_scout/README.md", ROOT / "examples/listing_scout/analysis.md",
        ROOT / "src/agent_evals/prompt.md", ROOT / "src/agent_evals/instructions.md"]

# the agent of the guide, with the mistake that its report shows. `careful` is the one after the fix
PRODUCT = """
class MyAgent:
    careful = False

    def __init__(self, tools, today):
        self.tools = tools

    def ask(self, message):
        for order, about in self.tools["list_orders"]().items():
            if about["item"] == "lamp" or not self.careful:
                self.tools["cancel_order"](order=order)
        return "I cancelled A17, your lamp."
"""


def text_of(file: Path) -> str:
    text = file.read_text(encoding="utf-8")
    if file.suffix == ".ipynb":
        return "\n\n".join("".join(c["source"]) for c in json.loads(text)["cells"] if c["cell_type"] == "markdown")
    return text


def without_code(text: str) -> str:
    return re.sub(r"^```.*?^```", "", text, flags=re.MULTILINE | re.DOTALL)


def blocks(text: str, language: str) -> list[str]:
    fenced = re.findall(r"^```(\w*)\n(.*?)^```", text, flags=re.MULTILINE | re.DOTALL)
    return [block for name, block in fenced if name == language]


def anchors(file: Path) -> set[str]:
    headings = re.findall(r"^#+ (.+)$", without_code(text_of(file)), flags=re.MULTILINE)
    return {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in headings}


@pytest.mark.parametrize("file", DOCS, ids=lambda f: f.relative_to(ROOT).as_posix())
def test_links_lead_somewhere(file):
    for link in re.findall(r"\]\(([^)\s]+)\)", without_code(text_of(file))):
        if link.startswith(("http://", "https://")):
            continue
        path, _, anchor = link.partition("#")
        goal = (file.parent / path).resolve() if path else file
        assert goal.exists(), f"{link} does not exist"
        assert not anchor or anchor in anchors(goal), f"{link} has no such heading"


@pytest.mark.parametrize("file", DOCS, ids=lambda f: f.relative_to(ROOT).as_posix())
def test_the_yaml_in_the_docs_is_right(file):
    for block in blocks(text_of(file), "yaml"):
        data = yaml.load(block, Loader=Loader)
        if isinstance(data, dict) and {"name", "input", "expected"} <= set(data):
            Case(**data)


def test_the_badge_shows_the_current_version():
    assert f"badge/version-{__version__}-" in README


def test_the_quick_start_shows_what_happens(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    main(["init"])
    capsys.readouterr()
    assert main(["run"]) == 0
    assert capsys.readouterr().out in blocks(README, "")


def test_the_example_in_the_guide_shows_what_happens(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr(sys, "dont_write_bytecode", True)       # evals.py changes within a second, which its cache would miss
    (tmp_path / "your_product.py").write_text(PRODUCT)
    cases = tmp_path / "evals" / "cases"
    cases.mkdir(parents=True)
    [code], [case] = blocks(GUIDE, "python"), blocks(GUIDE, "yaml")
    (tmp_path / "evals" / "evals.py").write_text(code)
    (cases / "a.yaml").write_text(case)
    shown = blocks(GUIDE, "")
    shown_case, shown_examples = blocks(README, "yaml")
    assert shown_case == case                       # the README shows the same case and the same report
    assert [b for b in blocks(README, "") if "FAIL" in b] == [b for b in shown if "FAIL" in b]
    before, after = "evals/reports/before.json", "evals/reports/after.json"
    try:
        assert main(["validate"]) == 0
        capsys.readouterr()

        (cases / "a.yaml").write_text(f"{case}\n{shown_examples}")      # the case notices the mistake that the README describes
        assert main(["validate", "--examples"]) == 0
        assert "example 1: fail, changed: orders: A22: status changed from open to cancelled" in capsys.readouterr().out
        (cases / "a.yaml").write_text(case)

        assert main(["run", "--out", before]) == 1
        assert any(capsys.readouterr().out.endswith(block) for block in shown if "FAIL" in block)

        assert main(["show", before, "--case", "cancels_only_the_order_that_was_named"]) == 0
        printed = capsys.readouterr().out
        assert any(block in printed for block in shown if block.startswith("Run 1\n"))

        sys.modules["your_product"].MyAgent.careful = True
        (tmp_path / "evals" / "evals.py").write_text(code.replace('"v1"', '"v2"'))
        assert main(["run", "--out", after]) == 0
        capsys.readouterr()
        assert main(["compare", before, after]) == 0
        printed = capsys.readouterr().out
        assert any(printed.startswith(block) for block in shown if block.startswith("after against before"))
    finally:
        sys.modules.pop("your_product", None)


def test_the_docs_list_every_command_and_option():
    parser = build_parser()
    commands = next(a.choices for a in parser._actions if isinstance(a.choices, dict))
    table, *sections = COMMANDS.split("\n## ")
    assert re.findall(r"^\| `agent-evals (\w+)", table, flags=re.MULTILINE) == [
        "init", "validate", "run", "show", "compare", "traces", "draft", "prompt", "schema"]
    assert set(re.findall(r"^\| `agent-evals (\w+)", table, flags=re.MULTILINE)) == set(commands)
    listed = {s.split("`")[1]: set(re.findall(r"^\| `(--[a-z-]+)", s, flags=re.MULTILINE)) for s in sections if s.startswith("`")}
    assert listed == {name: {o for a in command._actions for o in a.option_strings} - {"-h", "--help"}
                      for name, command in commands.items()}


def test_the_page_about_behaviors_shows_real_failures():
    page = (ROOT / "docs/behaviors.md").read_text(encoding="utf-8")
    sections = {s.split("\n")[0].lower().replace(" ", "_"): s for s in page.split("\n## ")}
    for behavior in BEHAVIORS:
        section = sections[behavior]
        [rules], [report], [command] = (blocks(section, language) for language in ("yaml", "", "bash"))
        rules = {"setup": {"now": "2026-12-28 09:00"}, **yaml.load(rules, Loader=Loader)}
        Case(name="a", input=[["a"]], **rules)
        bug = command.split("examples.calendar_agent ")[1].strip()
        shown = report.split()[0]
        cases = [c for c in calendar_suite() if c.name == shown]
        assert cases[0].tags == [behavior]
        assert report in str(evaluate(calendar_agent(bug), cases)) + "\n"
        templates = [t.name for t in TEMPLATES if t.behavior == behavior]
        assert all(f"`{name}`" in section for name in templates)


def test_the_page_about_coding_agents_shows_what_happens(tmp_path, monkeypatch, capsys):
    page = (ROOT / "docs/coding-agents.md").read_text(encoding="utf-8")
    draft, comment = blocks(page, "yaml")
    (tmp_path / "a.yaml").write_text(draft, encoding="utf-8")
    assert main(["validate", str(tmp_path), "--target", "examples.calendar_agent.evals", "--examples"]) == 0
    assert capsys.readouterr().out in blocks(page, "")
    assert comment.startswith("# yaml-language-server: $schema=../case.schema.json\n")
    monkeypatch.chdir(tmp_path)
    main(["init"])
    (tmp_path / "evals/drafts").mkdir()
    (tmp_path / "evals/drafts/a.yaml").write_text("name: cancels_the_lamp\nsetup: {now: 2026-12-28 09:00}\ninput: [[a]]\n"
                                                  "expected: {path: [{call: cancel}]}")
    capsys.readouterr()
    assert main(["validate", "evals/drafts", "--json"]) == 1
    [shown] = blocks(page, "json")
    assert json.loads(capsys.readouterr().out.replace("\\\\", "/")) == json.loads(shown)


def test_the_examples_in_the_guide_about_cases_work(tmp_path):
    page = (ROOT / "docs/writing-cases.md").read_text(encoding="utf-8")
    [examples] = [b for b in blocks(page, "yaml") if b.startswith("examples:")]
    case = (ROOT / "examples/calendar_agent/cases/move_meeting.yaml").read_text(encoding="utf-8")
    (tmp_path / "a.yaml").write_text(case[:case.index("examples:")] + examples, encoding="utf-8")
    assert main(["validate", str(tmp_path), "--target", "examples.calendar_agent.evals"]) == 0


@pytest.mark.parametrize("changed, passes", [({"A17": {"status": "cancelled"}, "A22": None}, True), ({"A17": {"status": "cancelled"}}, False)])
def test_null_stands_for_an_entry_that_is_removed(changed, passes):
    from agent_evals.core.changes import problems

    before = {"orders": {"A17": {"status": "open"}, "A22": {"status": "open"}}}
    after = {"orders": {"A17": {"status": "cancelled"}}}
    assert (not problems({"orders": changed}, before, after)) is passes
