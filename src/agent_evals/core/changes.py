"""Compare two states, and compare what changed with what a case said should change."""

from __future__ import annotations

import re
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


def diff(before: Any, after: Any) -> dict[str, Any]:
    """What changed in one part of the state. For lists, the order of the items does not count."""
    if isinstance(before, list) and isinstance(after, list):
        return {"added": subtract(after, before), "removed": subtract(before, after)}
    return {"before": before, "after": after}


def subtract(items: list, other: list) -> list:
    left = list(other)
    result = []
    for item in items:
        if item in left:
            left.remove(item)
        else:
            result.append(item)
    return result


def problems(expected: dict[str, Any], before: dict[str, Any], after: dict[str, Any]) -> list[Problem]:
    """Every difference between what a case allows and what happened. A part it does not list may not change."""
    found = []
    for part in {**before, **after, **expected}:
        old, new = before.get(part), after.get(part)
        if part not in expected:
            if old != new:
                found += unlisted(part, old, new)
        elif expected[part] != ANY:
            found += compare(part, expected[part], old, new)
    return found


def unlisted(part: str, old: Any, new: Any) -> list[Problem]:
    if isinstance(old, dict) and isinstance(new, dict):     # name the entry, since the whole mapping can be long
        return [Problem(f"{part}: {p.reason}", part) for p in problems({}, old, new)]
    change = diff(old, new)
    if "added" not in change:
        return [Problem(f"{part} changed from {show(old)} to {show(new)}, which the case does not list", part)]
    return unlisted_items(part, change["added"], change["removed"])


def unlisted_items(part: str, added: list, removed: list) -> list[Problem]:
    """Two items that start with the same field are one that was changed. It is clearer to say what is different."""
    found, removed = [], list(removed)
    for item in added:
        was = [i for i in removed if same_name(item, i)]
        if len(was) == 1:
            removed.remove(was[0])
            first = next(iter(item))
            fields = [k for k in {**was[0], **item} if was[0].get(k) != item.get(k)]
            what = ", ".join(f"{k} changed from {show(was[0].get(k))} to {show(item.get(k))}" for k in fields)
            found.append(Problem(f"{part}: {show({first: item[first]})} {what}, which the case does not list", part, item))
        else:
            found.append(Problem(f"{part}: {show(item)} was added, which the case does not list", part, item))
    return found + [Problem(f"{part}: {show(i)} was removed, which the case does not list", part, i) for i in removed]


def compare(part: str, expected: Any, old: Any, new: Any) -> list[Problem]:
    if isinstance(old, list) and isinstance(new, list):
        return compare_lists(part, expected, old, new)
    if isinstance(old, dict) and isinstance(new, dict) and isinstance(expected, dict):
        return [Problem(f"{part}: {p.reason}", part) for p in problems(expected, old, new)]
    if matches(expected, new):
        return []
    return [Problem(f"{part}: got {show(new)}, expected {show(expected)}", part)]


def compare_lists(part: str, expected: Any, old: list, new: list) -> list[Problem]:
    """A plain list says what the new items are. An item that starts with the same field is replaced."""
    if isinstance(expected, dict) and set(expected) <= {"added", "removed"}:
        want_added, want_removed = expected.get("added", []), expected.get("removed", [])
        replaced = [None] * len(want_added)
    elif isinstance(expected, list):
        want_added = expected
        replaced = [replaces(part, item, old) for item in expected]
        want_removed = [r for r in replaced if r is not None]
    else:
        raise ValueError(f"changed: {part} must be any, a list of items, or a mapping with added and removed")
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
            found.append(Problem(f"{part}: got {show(near)}, expected {show(want)}", part, near))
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


def same_name(want: Any, item: Any) -> bool:
    if not isinstance(want, dict) or not isinstance(item, dict) or not want:
        return False
    first = next(iter(want))
    return first not in TEXT_RULES and first in item and item[first] == want[first]


def item_matches(want: Any, item: Any, was: Optional[dict] = None) -> bool:
    """A field that the case does not mention has to be the same as before, or not be there at all."""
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
        rest = {k: v for k, v in rest.items() if k not in covered}
    was = {k: v for k, v in (was or {}).items() if k not in fields}
    return all(k in was and was[k] == v for k, v in rest.items()) and (bool(rules) or set(was) <= set(rest))


def matches(want: Any, value: Any) -> bool:
    if want == ANY:
        return True
    if isinstance(want, dict) and want and set(want) <= TEXT_RULES:
        return isinstance(value, str) and not missing_text(want, value)
    if isinstance(want, dict) and isinstance(value, dict):
        return item_matches(want, value)
    return want == value


def missing_text(rules: dict[str, Any], text: str) -> list[str]:
    """What the text should say and does not. Upper case, spacing and parts of longer words do not count."""
    every, some = (as_list(rules.get(k, [])) for k in ("contains", "contains_any"))
    missing = [p for p in every if not says(text, p)]
    if some and not any(says(text, p) for p in some):
        missing.append(" or ".join(some))
    return missing


def says(text: str, phrase: str) -> bool:
    text, phrase = (t.replace("\u2019", "'") for t in (text, phrase))      # models often write curly apostrophes
    words = r"\s+".join(re.escape(w) for w in phrase.split())
    return re.search(rf"(?<!\w){words}(?!\w)", text, re.IGNORECASE) is not None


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


def show(value: Any) -> str:
    if isinstance(value, dict):
        return "{" + ", ".join(f"{k}: {show(v)}" for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(show(v) for v in value) + "]"
    return str(value)
