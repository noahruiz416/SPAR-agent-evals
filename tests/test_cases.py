"""A mistake in a case file is reported when it is loaded."""

import pytest

from agent_evals import Case, CaseError, load_cases

GOOD = """
name: a
severity: minor
tags: [x]
source: PM
setup: {now: 2026-12-28 09:00}
input: [[hi]]
expected: {answer: {contains: hello}}
"""


def load(tmp_path, text):
    file = tmp_path / "case.yaml"
    file.write_text(text, encoding="utf-8")
    return load_cases(file)


def test_only_four_fields_are_required(tmp_path):
    case = load(tmp_path, "\n".join(l for l in GOOD.splitlines() if l[:4] not in ("seve", "tags", "sour")))[0]
    assert (case.severity, case.tags, case.source) == ("major", [], "")


def test_values_stay_as_written(tmp_path):
    text = GOOD.replace("09:00}", "09:00, when: 14:00, day: 2026-12-28, word: no, code: 007, on: 1.5, ok: true, n: 12, gone: null}")
    case = load(tmp_path, text)[0]
    assert case.state == {"when": "14:00", "day": "2026-12-28", "word": "no", "code": "007", "on": 1.5,
                          "ok": True, "n": 12, "gone": None}
    assert str(case.now) == "2026-12-28 09:00:00"


def test_a_file_can_hold_a_list_and_a_folder_can_hold_files(tmp_path):
    one = "- " + GOOD.strip().replace("\n", "\n  ")
    (tmp_path / "more").mkdir()
    (tmp_path / "a.yaml").write_text(one + "\n" + one.replace("name: a", "name: b"))
    (tmp_path / "more" / "c.yml").write_text(GOOD.replace("name: a", "name: c"))
    assert [c.name for c in load_cases(tmp_path)] == ["a", "b", "c"]


@pytest.mark.parametrize("old, new, reason", [
    ("source: PM", "source: PM\nseverty: minor", "unknown keys: severty"),
    ("source: PM", "source: [PM]", "source must be text"),
    ("minor", "urgent", "severity must be one of"),
    ("[[hi]]", "[hi]", "input must be"),
    ("[[hi]]", "[[]]", "input must be"),
    ("now: 2026-12-28 09:00", "", "needs a now"),
    ("09:00}", "09:00, failures: [{tool: t}]}", "needs a tool and an error"),
    ("09:00}", "09:00, failures: [{tool: t, error: e, time: 1}]}", "unknown keys: time"),
    ("{answer: {contains: hello}}", "", "expected is empty"),
    ("answer:", "anser:", "unknown keys: anser"),
    ("contains:", "contain:", "unknown keys: contain"),
    ("contains: hello", "contains: 5", "put numbers in quotes"),
    ("{answer: {contains: hello}}", "{path: [{before: x}]}", "a path rule is"),
    ("contains: hello", "bullets: many", "bullets must be"),
    ("name: a", "name: a\nname: b", "name is there twice"),
])
def test_mistakes_are_named(tmp_path, old, new, reason):
    assert old in GOOD
    with pytest.raises(CaseError, match=reason) as error:
        load(tmp_path, GOOD.replace(old, new, 1))
    assert "case.yaml" in str(error.value)


def test_an_empty_folder_is_not_a_passing_suite(tmp_path):
    with pytest.raises(CaseError, match="no cases"):
        load_cases(tmp_path)


def test_the_cases_in_a_folder_can_share_a_setup(tmp_path):
    (tmp_path / "setup.yaml").write_text("now: 2026-12-28 09:00\nbooks: [{title: A}]\norders: []")
    (tmp_path / "a.yaml").write_text(GOOD.replace("setup: {now: 2026-12-28 09:00}", "setup: {orders: [{order: B7}]}"))
    (tmp_path / "b.yaml").write_text(GOOD.replace("setup: {now: 2026-12-28 09:00}\n", "").replace("name: a", "name: b"))
    a, b = load_cases(tmp_path)
    assert a.state == {"books": [{"title": "A"}], "orders": [{"order": "B7"}]}
    assert b.state["orders"] == [] and b.now == a.now and b.state["books"] is not a.state["books"]
    assert load_cases(tmp_path / "a.yaml") == [a]
    (tmp_path / "setup.yaml").write_text("[1]")
    with pytest.raises(CaseError, match="setup.yaml must be a mapping"):
        load_cases(tmp_path)


def test_keys_are_text_like_in_the_data_of_a_mock(tmp_path):
    found, = load(tmp_path, GOOD.replace("setup: {now: 2026-12-28 09:00}", "setup: {now: 2026-12-28 09:00, orders: {17: {status: open}}}"))
    assert found.state == {"orders": {"17": {"status": "open"}}}


def test_a_mistake_in_a_shared_setup_names_that_file(tmp_path):
    (tmp_path / "a.yaml").write_text(GOOD)
    (tmp_path / "setup.yaml").write_text("now: [")
    with pytest.raises(CaseError, match=r"setup.yaml, line \d"):
        load_cases(tmp_path)
    (tmp_path / "setup.yaml").write_text("# nothing yet")
    assert load_cases(tmp_path)


def test_keys_are_text_in_python_as_well(tmp_path):
    found = Case("a", {"now": "2026-12-28 09:00", "orders": {17: "x"}}, [["hi"]], {"changed": {"orders": {17: "y"}}})
    assert found.state == {"orders": {"17": "x"}} and found.expected == {"changed": {"orders": {"17": "y"}}}
    with pytest.raises(CaseError, match="17 is there twice"):
        load(tmp_path, GOOD.replace("setup: {now: 2026-12-28 09:00}", 'setup: {now: 2026-12-28 09:00, orders: {17: a, "17": b}}'))


def test_an_empty_text_would_be_in_every_reply(tmp_path):
    with pytest.raises(CaseError, match="contains has an empty text"):
        load(tmp_path, GOOD.replace("contains: hello", "contains: ['']"))


def test_true_and_null_can_be_written_as_in_python(tmp_path):
    text = GOOD.replace("09:00}", "09:00, a: True, b: FALSE, c: Null, d: 'True', e: No, f: Truely}")
    assert load(tmp_path, text)[0].state == {"a": True, "b": False, "c": None, "d": "True", "e": "No", "f": "Truely"}


def test_a_merge_key_does_not_become_a_field(tmp_path):
    with pytest.raises(CaseError, match=r"line 1: << is not supported, so write the fields out"):
        load(tmp_path, GOOD.strip().replace("name: a", "name: {<<: {b: 1}}"))
    quoted = load(tmp_path, GOOD.replace("09:00}", "09:00, a: {'<<': 1}}"))
    assert quoted[0].state == {"a": {"<<": 1}}


def test_aliases_that_grow_or_never_end_are_a_mistake(tmp_path):
    bomb = "a0: &a0 [x, x, x, x, x, x, x, x, x, x]\n" + "".join(
        f"a{i}: &a{i} [{', '.join([f'*a{i - 1}'] * 10)}]\n" for i in range(1, 10))
    for text, reason in ((bomb, "aliases"), ("a: &a [*a]", "contains itself"), ("[" * 5_000, "nested too deep")):
        with pytest.raises(CaseError, match=reason):
            load(tmp_path, text)
    shared = GOOD.replace("09:00}", "09:00, one: &one {a: 1}, two: *one}")
    assert load(tmp_path, shared)[0].state["two"] == {"a": 1}
