"""Compare two states, and compare what changed with what a case said should change."""

from __future__ import annotations

import json
import re
import unicodedata
from bisect import bisect_left
from dataclasses import dataclass
from typing import Any, Optional

ANY = "any"
TEXT_RULES = {"contains", "contains_any"}


@dataclass
class Problem:
    """One change that should not have happened, or one that should have."""

    reason: str
    part: str               # the part of the state it is in
    item: Any = None        # the item that was added or removed by mistake, if there is one
    keys: tuple[str, ...] = ()      # where in the part it is, if the part is a mapping

    def inside(self, part: str) -> "Problem":
        """The same problem, seen from the mapping that it is in."""
        return Problem(f"{part}: {self.reason}", part, self.item, (self.part, *self.keys))


def diff(before: Any, after: Any) -> dict[str, Any]:
    """What changed in one part of the state. For lists, the order of the items does not count."""
    if isinstance(before, list) and isinstance(after, list):
        return {"added": subtract(after, before), "removed": subtract(before, after)}
    return {"before": before, "after": after}


def same(a: Any, b: Any) -> bool:
    """Equal, and false is not 0. In Python it is."""
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(v, b[k]) for k, v in a.items())
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(map(same, a, b))
    return a == b and isinstance(a, bool) == isinstance(b, bool)


def subtract(items: list, other: list) -> list:
    left = list(other)
    result = []
    for item in items:
        found = next((i for i, o in enumerate(left) if same(item, o)), None)
        if found is None:
            result.append(item)
        else:
            del left[found]
    return result


def problems(expected: dict[str, Any], before: dict[str, Any], after: dict[str, Any]) -> list[Problem]:
    """Every difference between what a case allows and what happened. A part it does not list may not change."""
    found = []
    for part in {**before, **after, **expected}:
        old, new = before.get(part), after.get(part)
        if part not in expected:
            if (part in before) != (part in after) and old is new is None:
                found.append(Problem(f"{part} was {'added' if part in after else 'removed'} without a value, which the case does not list", part))
            elif not same(old, new):
                found += unlisted(part, old, new)
        elif expected[part] != ANY:
            found += check_part(part, expected[part], old, new)
    return found


def unlisted(part: str, old: Any, new: Any) -> list[Problem]:
    if isinstance(old, dict) and isinstance(new, dict):     # name the entry, since the whole mapping can be long
        return [p.inside(part) for p in problems({}, old, new)]
    change = diff(old, new)
    if "added" not in change:
        return [Problem(f"{part} {describe_edit(old, new)}, which the case does not list", part)]
    return unlisted_items(part, change["added"], change["removed"])


def unlisted_items(part: str, added: list, removed: list) -> list[Problem]:
    """Two items that start with the same field are one that was changed. It is clearer to say what is different."""
    found, removed = [], list(removed)
    for item in added:
        earlier = [i for i in removed if same_name(item, i)]
        if len(earlier) == 1:
            [old] = earlier
            removed.remove(old)
            name = next(iter(item))
            edits = ", ".join(f"{k} {describe_edit(old.get(k), item.get(k))}" for k in {**old, **item} if old.get(k) != item.get(k))
            what = f"{show({name: item[name]})} {edits}"
        else:
            what = f"{show(item)} was added"
        found.append(Problem(f"{part}: {what}, which the case does not list", part, item))
    return found + [Problem(f"{part}: {show(i)} was removed, which the case does not list", part, i) for i in removed]


def describe_edit(old: Any, new: Any) -> str:
    if old is None:
        return f"was added as {show(new)}"
    return f"was removed, and was {show(old)}" if new is None else f"changed from {show(old)} to {show(new)}"


def check_part(part: str, expected: Any, old: Any, new: Any) -> list[Problem]:
    if isinstance(old, dict) and isinstance(expected, dict):
        rules = {k: v for k, v in expected.items() if k in TEXT_RULES and k not in old}
        if rules:
            raise ValueError(f"changed: {part} has fields of its own, so put the text rule under one of them, such as "
                             f"{next(iter(old), 'note')}: {show(rules)}")
    if isinstance(old, list) and isinstance(new, list):
        return check_lists(part, expected, old, new)
    if isinstance(old, dict) and isinstance(new, dict) and isinstance(expected, dict):
        return [p.inside(part) for p in problems(expected, old, new)]
    if matches(expected, new):
        return []
    return [Problem(f"{part}: {got(new, expected)}", part)]


def check_lists(part: str, expected: Any, old: list, new: list) -> list[Problem]:
    """A plain list says what the new items are. An item that starts with the same field is replaced."""
    if isinstance(expected, dict) and set(expected) <= {"added", "removed"} and all(isinstance(v, list) for v in expected.values()):
        want_added, want_removed = expected.get("added", []), expected.get("removed", [])
        for item in assign(want_removed, old, matches)[1]:
            raise ValueError(f"changed: {part} removes {show(item)}, but the setup has no item with exactly these fields")
        replaced: list[Optional[dict]] = [None] * len(want_added)
    elif isinstance(expected, list):
        want_added = expected
        replaced = [replaces(part, item, old) for item in expected]
        check_replaced(part, expected, replaced)
        want_removed = [r for r in replaced if r is not None]
    else:
        raise ValueError(f"changed: {part} must be any, a list of items, or a mapping with a list under added or removed")
    change = diff(old, new)
    pairs = list(zip(want_added, replaced))
    extra, absent = assign(pairs, change["added"], lambda pair, item: item_matches(pair[0], item, pair[1]))
    found = []
    for want, _ in absent:
        # the closest item makes the reason readable, e.g. the right meeting at the wrong time
        near = next((i for i in extra if same_name(want, i)), None)
        if near is None and len(extra) == len(absent) == 1:
            near = extra[0]
        if near is None:
            found.append(Problem(f"{part}: expected {show(want)}, and it is not there", part))
        else:
            extra.remove(near)
            found.append(Problem(f"{part}: {got(near, want)}", part, near))
    gone, still_there = assign(want_removed, change["removed"], lambda want, item: matches(want, item))
    found += unlisted_items(part, extra, gone)
    # an absent item already explains why the one it replaces is still there
    if not absent:
        found += [Problem(f"{part}: {show(i)} is still there", part) for i in still_there]
    return found


def replaces(part: str, item: Any, old: list) -> Optional[dict]:
    """The starting item that an expected item replaces, which is the one with the same first field."""
    options = [o for o in old if same_name(item, o)]
    if len(options) > 1:
        raise ValueError(f"changed: {part} has several items like {show(item)}, "
                         "so list what is added and removed instead")
    return options[0] if options else None


def check_replaced(part: str, expected: list, replaced: list[Optional[dict]]) -> None:
    """Mistakes in the case. Without this, they would look like a failure of the agent, or let one pass."""
    seen: list[dict] = []
    for item, old in zip(expected, replaced):
        if old is None:
            continue
        if old in seen:
            raise ValueError(f"changed: {part} has two items that replace {show(old)}, so list what is added and removed instead")
        if {**old, **item} == old and ANY not in item.values():
            raise ValueError(f"changed: {part} lists {show(item)}, which is the same in the setup. List only what is new or different")
        rules = {k: v for k, v in item.items() if k in TEXT_RULES}
        texts = [k for k, v in old.items() if k not in item and (v is None or isinstance(v, str))]
        if rules and len(texts) > 1:        # the agent could write the text over the wrong one
            raise ValueError(f"changed: {part} has a text rule for {show(old)}, and the text could be in {' or '.join(texts)}. "
                             f"Put the rule under the field, such as {texts[0]}: {show(rules)}")
        seen.append(old)


def same_name(want: Any, item: Any) -> bool:
    if not isinstance(want, dict) or not isinstance(item, dict) or not want:
        return False
    first = next(iter(want))
    return first not in TEXT_RULES and first in item and item[first] == want[first]


def item_matches(want: Any, item: Any, was: Optional[dict] = None) -> bool:
    """A field that the case does not mention has to be the same as before. A new item can't have such a field."""
    if not isinstance(want, dict) or not isinstance(item, dict):
        return matches(want, item)
    rules = {k: v for k, v in want.items() if k in TEXT_RULES}
    fields = {k: v for k, v in want.items() if k not in TEXT_RULES}
    if not all(k in item and matches(v, item[k]) for k, v in fields.items()):
        return False
    rest = {k: v for k, v in item.items() if k not in fields}
    if rules:
        covered = [k for k, v in rest.items() if isinstance(v, str) and matches(rules, v)]
        if not covered:
            return False
        if was is not None and sum(k not in was or not same(was[k], rest[k]) for k in covered) > 1:
            return False        # the rule is for one field, so a second one cannot change with it
        rest = {k: v for k, v in rest.items() if k not in covered}
    was = {k: v for k, v in (was or {}).items() if k not in fields}
    return all(k in was and same(was[k], v) for k, v in rest.items()) and set(was) <= set(item)


def matches(want: Any, value: Any) -> bool:
    if want == ANY:
        return True
    if isinstance(want, dict) and want and set(want) <= TEXT_RULES:
        return isinstance(value, str) and not missing_text(want, value)
    if isinstance(want, dict) and isinstance(value, dict):
        return item_matches(want, value)
    return same(want, value)


def missing_text(rules: dict[str, Any], text: str) -> list[str]:
    """What the text should say and does not. Upper case, spacing and parts of longer words do not count."""
    every, some = (as_list(rules.get(k, [])) for k in ("contains", "contains_any"))
    missing = [p for p in every if not says(text, p)]
    if some and not any(says(text, p) for p in some):
        missing.append(some[0] if len(some) == 1 else f"any of [{', '.join(some)}]")
    return missing


# characters that models often write in place of the ones on a keyboard: curly apostrophes, special hyphens and dashes
KEYBOARD = str.maketrans({"\u2018": "'", "\u2019": "'", "\u2010": "-", "\u2011": "-", "\u2013": "-", "\u200b": None})


# *3pm* or __3pm__, but not the underscores in order_id. Without a limit, a long reply with many of these takes minutes
EMPHASIS = re.compile(r"(?<![\w*])(\*|_{1,2})(?=\S)(.{1,300}?)(?<=\S)\1(?![\w*])")


def says(text: str, phrase: str) -> bool:
    text, phrase = (unicodedata.normalize("NFC", t).translate(KEYBOARD) for t in (text, phrase))
    if "**" not in phrase:      # January **3** says January 3
        text = text.replace("**", "")
    return any(finds(t, phrase) for t in dict.fromkeys((text, EMPHASIS.sub(r"\2", text))))


def finds(text: str, phrase: str) -> bool:
    words = r"\s+".join(re.escape(w) for w in phrase.split())
    starts = r"(?<!\w)" if re.match(r"\w", words) else ""       # a phrase such as $40 may follow a letter, as in US$40
    ends = r"(?!\w)" if re.search(r"\w$", words) else ""
    numbers = None      # only once, because a long reply can have thousands of both
    for m in re.finditer(f"{starts}{words}{ends}", text, re.IGNORECASE):
        numbers = numbers or Numbers(text)
        if not numbers.cut_by(m.start(), m.end()):
            return True
    return False


NUMBER = re.compile(r"\d{1,3}(,\d{3})+(\.\d+)?|\d+\.\d+")
TIME = re.compile(r"(?<![\d:])\d{1,2}(?::\d\d){1,2}(?![\d:])")


class Numbers:
    """Where the numbers and the times in a text are."""

    def __init__(self, text: str):
        self.text = text
        numbers = ((m.start(), m.start() + len(n)) for m in re.finditer(r"\d[\d.,]*", text) if NUMBER.fullmatch(n := m[0].rstrip(".,")))
        self.kinds = [([m.span() for m in TIME.finditer(text)], "(:00)+"), (list(numbers), r"\.0+")]

    def cut_by(self, start: int, end: int) -> bool:
        """Whether a phrase begins or ends in the middle of a number or a time.

        The 200 in 4,200 and in 200.75 does, and so does the 10 in 10:30. The 200 in 200.00 and the 10 in 10:00 do not.
        """
        for spans, nothing in self.kinds:
            for edge in (start, end):
                before = bisect_left(spans, (edge,)) - 1        # the last one that starts before this edge
                if before >= 0 and edge < spans[before][1]:
                    first, last = spans[before]
                    if not (start <= first and re.fullmatch(nothing, self.text[end:last])):
                        return True
        return False


def as_list(value: Any) -> list:
    return value if isinstance(value, list) else [value]


def assign(wants: list, items: list, fits) -> tuple[list, list]:
    """Pair every want with its own item where possible. Returns the items and the wants left over."""
    owner: dict[int, int] = {}      # item to want

    def place(w: int, tried: set[int]) -> bool:
        for i, item in enumerate(items):
            if i not in tried and fits(wants[w], item):
                tried.add(i)
                if i not in owner or place(owner[i], tried):
                    owner[i] = w
                    return True
        return False

    left = [wants[w] for w in range(len(wants)) if not place(w, set())]
    return [item for i, item in enumerate(items) if i not in owner], left


def got(value: Any, want: Any) -> str:
    if show(value) != show(want):
        return f"got {show(value)}, expected {show(want)}"
    return (f"got {json.dumps(value, ensure_ascii=False)}, expected {json.dumps(want, ensure_ascii=False)}. One has text "
            "where the other has a number, so quotes are missing or not needed in the case")


def show(value: Any) -> str:
    if isinstance(value, dict):
        return "{" + ", ".join(f"{k}: {show(v)}" for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(show(v) for v in value) + "]"
    return str(value)
