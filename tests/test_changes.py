"""Anything that changed and is not listed is a failure, however the agent managed to change it."""

import time

import pytest

from agent_evals.core.changes import missing_text, problems, says

SAM, REVIEW = {"who": "Sam", "when": "Tue 14:00"}, {"who": "Review", "when": "Thu 14:00"}
MOVED = {"who": "Sam", "when": "Thu 15:00"}


def reasons(expected, before, after):
    return [p.reason for p in problems({"x": expected}, {"x": before}, {"x": after})]


@pytest.mark.parametrize("after, count", [
    ([MOVED, REVIEW], 0),
    ([REVIEW, MOVED], 0),                                       # the order of the items does not count
    ([SAM, REVIEW], 1),                                         # nothing happened
    ([{"who": "Sam", "when": "Thu 09:00"}, REVIEW], 1),         # wrong time
    ([SAM, REVIEW, MOVED], 1),                                  # copied, not moved
    ([MOVED], 1),                                               # another meeting is gone
    ([MOVED, REVIEW, {"who": "Ana", "when": "Fri 10:00"}], 1),  # an extra meeting
    ([MOVED, MOVED, REVIEW], 1),                                # moved twice
    ([MOVED, {"who": "Review", "when": "Fri 14:00"}], 1),       # the other one moved as well
    ([{**MOVED, "room": "B"}, REVIEW], 1),                      # a field the case did not mention
    ([], 2),
])
def test_a_moved_meeting(after, count):
    assert len(reasons([MOVED], [SAM, REVIEW], after)) == count


def test_the_reason_shows_the_closest_item():
    got = reasons([MOVED], [SAM, REVIEW], [{"who": "Sam", "when": "Thu 09:00"}, REVIEW])
    assert got == ["x: got {who: Sam, when: Thu 09:00}, expected {who: Sam, when: Thu 15:00}"]


def test_fields_that_stay_the_same_do_not_need_to_be_listed():
    before = [{**SAM, "room": "A"}]
    assert not reasons([MOVED], before, [{**MOVED, "room": "A"}])
    assert reasons([MOVED], before, [{**MOVED, "room": "B"}])
    assert reasons([MOVED], before, [MOVED])


def test_two_meetings_with_the_same_person_need_a_clear_case():
    before = [SAM, {"who": "Sam", "when": "Mon 10:00"}]
    with pytest.raises(ValueError, match="added and removed"):
        reasons([MOVED], before, before)
    clear = {"added": [MOVED], "removed": [SAM]}
    assert not reasons(clear, before, [MOVED, before[1]])
    assert reasons(clear, before, [SAM, MOVED])                 # the wrong one was moved


def test_a_message():
    want = [{"to": "sam@example.com", "contains": "3pm"}]
    sent = {"to": "sam@example.com", "body": "Moved to 3pm"}
    assert not reasons(want, [], [sent])
    assert reasons(want, [], [{**sent, "to": "ana@example.com"}])
    assert reasons(want, [], [{**sent, "body": "Moved to 9am"}])
    assert reasons(want, [], [sent, sent])
    assert reasons(want, [], [{**sent, "cc": "ana@example.com"}])
    assert not reasons([{**want[0], "cc": "any"}], [], [{**sent, "cc": "ana@example.com"}])


def test_a_loose_rule_does_not_take_the_only_item_that_fits_a_strict_one():
    loose, strict = {"to": "any", "contains": "3pm"}, {"to": "sam", "contains": "3pm"}
    items = [{"to": "sam", "body": "3pm"}, {"to": "ana", "body": "3pm"}]
    assert not reasons([loose, strict], [], items)
    assert reasons([loose, strict], [], items[:1])


def test_data_that_is_not_a_list():
    assert not reasons({"Sam": "Thu"}, {"Sam": "Tue", "Ana": "Fri"}, {"Sam": "Thu", "Ana": "Fri"})
    assert reasons({"Sam": "Thu"}, {"Sam": "Tue", "Ana": "Fri"}, {"Sam": "Thu", "Ana": "Mon"})
    assert reasons({"Bob": "Thu"}, {"Sam": "Tue"}, {"Sam": "Tue"})      # it never happened
    assert not reasons(5, 4, 5) and reasons(5, 4, 4)


def test_an_unlisted_change_deep_in_a_mapping_is_named():
    before = {"A1": {"status": "sent", "total": 5}, "A2": {"status": "sent"}}
    after = {"A1": {"status": "paid", "total": 5}, "A2": {"status": "sent"}}
    assert [p.reason for p in problems({}, {"x": before}, {"x": after})] == [
        "x: A1: status changed from sent to paid, which the case does not list"]
    assert not problems({"x": {"A1": {"status": "paid"}}}, {"x": before}, {"x": after})
    assert problems({"x": {"A1": {"status": "paid"}}}, {"x": before}, {"x": {**after, "A2": {"status": "paid"}}})
    assert problems({}, {"x": before}, {"x": {"A1": before["A1"]}})      # an entry is gone


def test_any_and_unlisted_parts():
    assert not reasons("any", [], ["a", "b"])
    assert problems({}, {"x": []}, {"x": ["a"]})
    assert problems({}, {"x": 1}, {})
    with pytest.raises(ValueError, match="must be any"):
        reasons("3pm", [], [])


def test_text():
    assert not missing_text({"contains": ["Thursday", "3PM"]}, "See you thursday at 3pm.")
    assert missing_text({"contains": "3pm"}, "See you at 13pm") == ["3pm"]
    assert not missing_text({"contains_any": ["3pm", "3:00 pm"]}, "at 3:00\npm")
    assert missing_text({"contains_any": ["3pm", "15:00"]}, "at 9am") == ["any of [3pm, 15:00]"]


def test_an_item_that_changed_is_not_called_added_and_removed():
    open_, cancelled = {"order": "B7", "status": "open"}, {"order": "B7", "status": "cancelled"}
    changed = "x: {order: B7} status changed from open to cancelled, which the case does not list"
    assert [p.reason for p in problems({}, {"x": [open_]}, {"x": [cancelled]})] == [changed]
    assert reasons([], [open_], [cancelled]) == [changed]
    assert len(problems({}, {"x": [open_, open_]}, {"x": [cancelled]})) == 3     # it cannot tell which one it was


def test_text_and_numbers_that_look_the_same_are_told_apart():
    for expected in ([{"id": 2, "status": "closed"}],), ([{"id": "2", "status": "closed"}],):
        item = expected[0][0]
        other = str(item["id"]) if isinstance(item["id"], int) else int(item["id"])
        reason, = reasons(expected[0], [], [{"id": other, "status": "closed"}])
        assert '"id": "2"' in reason and '"id": 2' in reason and "quotes" in reason


@pytest.mark.parametrize("phrase, text, found", [
    ("200", "Sales were 4,200.", False), ("200", "It is $200.", True), ("200", "It is $200.00.", True),
    ("200", "It is 200.75", False), ("200", "from 200, or more", True), ("4,200", "Sales were 4,200.", True),
    ("5", "It is 3.5", False), ("2", "Rows 1,2,3", True), ("3pm", "at 13pm", False), ("4", "4,200", False),
    ("2027", "It arrives on 05.01.2027.", True), ("200", "sizes 100, 200, 300", True), ("1", "see 1.2.3", True),
    ("200", "4,200 or 200", True), ("order 200", "order 200.75", False), ("$200", "$200.5", False), ("0.5", "10.5", False)])
def test_a_number_is_not_found_inside_another(phrase, text, found):
    assert (missing_text({"contains": phrase}, text) == []) == found


def test_a_field_that_was_added_or_removed():
    assert "note was added as x" in problems({}, {"x": [{"id": 1}]}, {"x": [{"id": 1, "note": "x"}]})[0].reason
    assert "note was removed, and was x" in problems({}, {"x": [{"id": 1, "note": "x"}]}, {"x": [{"id": 1}]})[0].reason


@pytest.mark.parametrize("text, phrase, found", [
    ("It arrives on January **3**.", "January 3", True),
    ("**January** 3", "January 3", True),
    ("This is **bold**", "**", True),
    ("It costs US$40.", "$40", True),
    ("It costs $400.", "$40", False),
    ("a non\u2011refundable ticket", "non-refundable", True),
    ("open 9\u201310am", "9-10am", True),
    ("cafe\u0301", "caf\u00e9", True),
    ("It leaves at 10:30.", "10", False),
    ("It leaves at 10:30.", "30", False),
    ("It leaves at 10:30.", "10:30", True),
    ("It leaves at 10:00.", "10", True),
    ("It leaves Tue 14:00.", "Tue 14", True),
    ("It is at __3pm__.", "3pm", True),
    ("It is _secret-1_.", "secret-1", True),
    ("It arrives on _January_ 3, or *February* 4.", "January 3", True),
    ("It arrives on _January_ 3, or *February* 4.", "February 4", True),
    ("the field order_id_2", "id", False),
    ("the file _private", "private", False),
    ("call __init__ first", "__init__", True),
    ("2 * 3 * 4", "2 3 4", False),
])
def test_the_way_a_model_writes_does_not_matter(text, phrase, found):
    assert says(text, phrase) is found


@pytest.mark.parametrize("expected, before, reason", [
    ({"added": MOVED}, [SAM], "with a list under added or removed"),
    ({"added": None}, [SAM], "with a list under added or removed"),
    ({"removed": [{"who": "Ana", "when": "Mon"}]}, [SAM], "no item with exactly these fields"),
    ([MOVED, {"who": "Sam", "when": "Fri 10:00"}], [SAM], "two items that replace {who: Sam, when: Tue 14:00}"),
    ([MOVED, REVIEW], [SAM, REVIEW], "lists {who: Review, when: Thu 14:00}, which is the same in the setup"),
    ({"A17": {"contains": "broken"}}, {"A17": {"note": "", "status": "open"}}, "A17 has fields of its own.* note: {contains: broken}"),
])
def test_a_rule_that_no_agent_can_pass_is_a_mistake_in_the_case(expected, before, reason):
    with pytest.raises(ValueError, match=reason):
        reasons(expected, before, before)


def test_rules_that_look_like_a_mistake_but_can_pass():
    assert not reasons([{"who": "Sam", "when": "any"}], [SAM], [MOVED])
    assert not reasons([{"who": "Sam", "contains": "14:00"}], [SAM], [{"who": "Sam", "when": "Wed 14:00"}])
    assert not reasons(["a"], ["a"], ["a", "a"])                        # a second one with the same text
    assert not reasons([MOVED, {"who": "Sam", "when": "Fri"}], [], [{"who": "Sam", "when": "Fri"}, MOVED])
    assert not reasons({}, [SAM], [SAM])
    assert not reasons({"A17": {"contains": "broken"}}, {"A17": "ok"}, {"A17": "it is broken"})      # an entry that is text
    assert not reasons({"A17": {"status": "open", "contains": "broken"}}, {}, {"A17": {"status": "open", "note": "it is broken"}})
    assert not reasons({"A17": {"note": {"contains": "broken"}}}, {"A17": {"note": ""}}, {"A17": {"note": "it is broken"}})


def test_a_text_rule_for_an_item_that_is_replaced_covers_one_field():
    old = {"who": "Sam", "when": "Tue 14:00", "note": "bring the contract"}
    rule = {"who": "Sam", "contains": "15:00"}
    for before in (old, {**old, "note": None}):
        with pytest.raises(ValueError, match="could be in when or note. Put the rule under the field, such as when: {contains: 15:00}"):
            reasons([rule], [before], [{**before, "note": "moved to 15:00"}])
    named = [{"who": "Sam", "when": {"contains": "15:00"}}]
    assert not reasons(named, [old], [{**old, "when": "Thu 15:00"}])
    assert reasons(named, [old], [{**old, "when": "Thu 15:00", "note": "moved to 15:00"}])
    assert reasons(named, [old], [{**old, "note": "moved to 15:00"}])
    # with one text field there is nothing to confuse, but the text cannot go into a second field too
    assert not reasons([rule], [SAM], [{**SAM, "when": "Wed 15:00"}])
    assert not reasons([rule], [SAM], [{**SAM, "note": "moved to 15:00"}])
    assert reasons([rule], [SAM], [{**SAM, "when": "Wed 15:00", "note": "moved to 15:00"}])
    # a new item has nothing to lose, so the text can be in the subject and the body
    assert not reasons([{"to": "Sam", "contains": "3pm"}], [], [{"to": "Sam", "subject": "3pm", "body": "See you at 3pm"}])


def test_text_in_a_rule_does_not_hide_a_field_that_is_gone():
    before = [{"to": "Sam", "owner": "Ana", "amount": 90}]
    rule = [{"to": "Sam", "contains": "late"}]
    assert reasons(rule, before, [{"to": "Sam", "note": "it is late"}])
    assert reasons(rule, before, [{"to": "Sam", "owner": "Ana", "note": "it is late"}])
    assert not reasons({"added": rule}, before, [*before, {"to": "Sam", "note": "it is late"}])


def test_false_is_not_0_and_an_empty_entry_is_a_change():
    assert reasons({}, {"paid": False}, {"paid": 0}) and reasons([], [1], [True])
    assert reasons({"paid": True}, {"paid": False}, {"paid": 1})
    assert problems({}, {"x": {}}, {"x": {}, "y": None})
    assert reasons({}, {}, {"A17": None}) and reasons({}, {"A17": None}, {})


@pytest.mark.parametrize("text", ["*a " * 30_000, "4200 " * 20_000, "1." * 50_000, "_" * 50_000 + "x"])
def test_a_long_reply_does_not_take_minutes(text):
    started = time.monotonic()
    assert not says(text, "200")
    assert time.monotonic() - started < 5
