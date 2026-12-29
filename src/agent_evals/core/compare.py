"""Compare two or more reports: what broke, what was fixed, and how success, cost and time differ."""

from __future__ import annotations

import random
import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable, Iterable, Literal, Optional

from .report import CaseResult, Report

Tally = tuple[int, int]     # the runs that passed, and all the runs that count


@dataclass
class Summary:
    """One report in numbers. A total that is not known for every run is None, so that a missing cost does not look like 0."""

    name: str
    runs: int                           # runs where the kit broke are left out, and counted in errors
    errors: int
    success: float
    low: float                          # 95% confidence interval of the success rate, see interval()
    high: float
    pass_k: float                       # share of cases where all k runs passed, which estimates pass^k
    cost: Optional[float]
    cost_per_success: Optional[float]
    tokens_in: Optional[int]
    tokens_out: Optional[int]
    seconds: Optional[float]            # median per run
    groups: dict[str, float]            # success for each independent group of cases
    note: str = ""


@dataclass
class Comparison:
    summaries: list[Summary]
    tables: dict[str, dict[str, list[Optional[float]]]]     # kind of tag, tag, success for each report
    changes: list[str]                  # every other report against the first one
    broke: list[str] = field(default_factory=list)      # the cases that passed in the first report and fail in another

    def table(self) -> str:
        """The numbers as markdown. Costs, tokens or times that no report has are left out."""
        rows = [["Name", "Success rate", "95% CI", "pass^k", "Cost", "Cost per success", "Tokens in",
                 "Tokens out", "Median time", "Notes"]]
        for s in self.summaries:
            rates = [f"{s.success:.0%}", f"{s.low:.0%}-{s.high:.0%}", f"{s.pass_k:.0%}"] if s.runs else ["unknown"] * 3
            rows.append([s.name, *rates,
                         known(s.cost, "${:.4f}"), known(s.cost_per_success, "${:.4f}"), known(s.tokens_in, "{:,}"),
                         known(s.tokens_out, "{:,}"), known(s.seconds, "{:.1f}s"), s.note])
        keep = [i for i in range(len(rows[0])) if i < 4 or any(row[i] != "unknown" for row in rows[1:])]
        parts = [markdown([[row[i] for i in keep] for row in rows])]
        for kind, tags in self.tables.items():
            rows = [[f"Success rate by {kind}", *tags]]
            for i, s in enumerate(self.summaries):
                rows.append([s.name, *(known(rates[i], "{:.0%}") for rates in tags.values())])
            parts.append(markdown(rows))
        return "\n\n".join(parts)

    def __str__(self) -> str:
        return "\n\n".join([*self.changes, self.table()])


def compare(reports: Iterable[Report], names: Optional[list[str]] = None, minimum: float = 0,
            group: Optional[str] = None) -> Comparison:
    """Compare two or more reports.

    minimum: the success rate that is needed to be ranked.
    group: a kind of tag, such as `world` for `world:3`. Cases that share one are not independent of each other,
        so the 95% confidence interval resamples whole groups.
    """
    reports = list(reports)
    names = list(names or [f"report {i}" for i in range(1, len(reports) + 1)])
    if len(names) != len(reports):
        raise ValueError("there must be one name for each report")
    if not reports:
        raise ValueError("there is nothing to compare")
    refuse_mixed(reports)
    summaries = [summarize(r, n, group) for r, n in zip(reports, names)]
    rank(reports, summaries, minimum, group)
    return Comparison(summaries, by_tag(reports, group),
                      [describe_changes(reports[0], r, names[0], n) for r, n in zip(reports[1:], names[1:])],
                      list(dict.fromkeys(name for r in reports[1:] for name in find_changes(reports[0], r)["Broke"])))


def refuse_mixed(reports: list[Report]) -> None:
    first = reports[0]
    for other in reports[1:]:
        if other.suite_version != first.suite_version:
            raise ValueError(f"these reports are from different versions of a suite, {first.suite_version} and "
                             f"{other.suite_version}, so they cannot be compared")
        different = what_differs(first, other) if first.suite_version is not None else []
        if different:
            raise ValueError(f"these reports cannot be compared, because they did not run the same: {'; '.join(different)}")


def what_differs(first: Report, second: Report) -> list[str]:
    """Why two reports of the same version of a suite did not run the same thing."""
    a, b = definitions(first), definitions(second)
    lists = {"only in the first report": [n for n in a if n not in b], "only in the second report": [n for n in b if n not in a],
             "with the same name but other contents": [n for n in a if n in b and a[n] != b[n]]}
    found = [f"{len(names)} case{'s' * (len(names) != 1)} {what}, such as {names[0]}" for what, names in lists.items() if names]
    return found + ([f"{first.runs} against {second.runs} runs per case"] if first.runs != second.runs else [])


def definitions(report: Report) -> dict[str, dict]:
    return {c.case.name: c.case.to_dict() for c in report.cases}


def summarize(report: Report, name: str, group: Optional[str] = None) -> Summary:
    runs = [r for c in report.cases for r in c.runs if r.status != "error"]
    errors = sum(len(c.runs) for c in report.cases) - len(runs)
    passed = sum(r.status == "pass" for r in runs)
    groups = by_group(report, group)
    low, high = interval(list(groups.values())) if groups else (0.0, 0.0)
    judged = [[r.status == "pass" for r in c.runs if r.status != "error"] for c in report.cases]
    judged = [c for c in judged if c]

    def total(what: Literal["tokens_in", "tokens_out", "cost"]):
        values = [v for r in runs if (v := r.run.total(what)) is not None]
        return sum(values) if values and len(values) == len(runs) else None

    cost = total("cost")
    times = [r.run.seconds for r in runs if r.run.seconds is not None]
    return Summary(name, len(runs), errors, passed / len(runs) if runs else 0.0, low, high,
                   statistics.fmean(all(c) for c in judged) if judged else 0.0, cost,
                   cost / passed if cost is not None and passed else None, total("tokens_in"), total("tokens_out"),
                   statistics.median(times) if times and len(times) == len(runs) else None,
                   {g: rate([tally]) for g, tally in groups.items()})


def by_group(report: Report, group: Optional[str]) -> dict[str, Tally]:
    """The runs of each group of cases that depend on each other. Without a kind of tag, that is each case."""
    found: dict[str, list[bool]] = defaultdict(list)
    for c in report.cases:
        tag = next((t for t in c.case.tags if group and t.startswith(f"{group}:")), c.case.name)
        found[tag] += [r.status == "pass" for r in c.runs if r.status != "error"]
    return {name: (sum(runs), len(runs)) for name, runs in found.items() if runs}


def rate(groups: Iterable[Tally]) -> float:
    """The success rate over all the runs, so a group with more runs counts for more."""
    passed, total = map(sum, zip(*groups))
    return passed / total


def interval(groups: list[Tally]) -> tuple[float, float]:
    """95% CI from resampling whole groups, since runs of the same case are not independent.

    Resampling has almost no width if nearly every group is the same, but groups that were not tested can still differ. So
    it is never narrower than the exact limit for that many groups with the same result.
    """
    low, high = resample(groups, rate)
    share = 0.025 ** (1 / len(groups))
    exact = share * rate(groups)
    return min(low, exact), max(high, exact + 1 - share)


def resample(groups: list, measure: Callable[[list], float], draws: int = 4000) -> tuple[float, float]:
    """The middle 95% of a measure, if it is taken again and again from groups that are picked at random."""
    rng = random.Random(0)
    found = sorted(measure(rng.choices(groups, k=len(groups))) for _ in range(draws))
    return found[int(draws * 0.025)], found[int(draws * 0.975) - 1]


def rank(reports: list[Report], summaries: list[Summary], minimum: float, group: Optional[str]) -> None:
    """Compare each report with the best one, using a paired bootstrap over the groups.

    It does not correct for the number of reports."""
    ranked: list[tuple[Summary, dict[str, Tally]]] = []
    for report, s in zip(reports, summaries):
        why = ["cut short"] if report.stopped else []
        why += [f"{s.errors} runs broke"] if s.errors else []
        why += ["below the minimum"] if s.runs and s.success < minimum else []
        if why:
            s.note = f"not ranked: {', '.join(why)}"
        else:
            ranked.append((s, by_group(report, group)))
    if len(summaries) < 2 or not ranked:
        return
    best, best_groups = max(ranked, key=lambda pair: pair[0].success)
    tied = sum(s.success == best.success for s, _ in ranked) > 1
    for s, groups in ranked:
        pairs = [(best_groups[g], groups[g]) for g in best_groups if g in groups]
        # with fewer than 6 that differ, even a sign test cannot reach 5%
        behind = sum(rate([a]) != rate([b]) for a, b in pairs) >= 6 and resample(pairs, gap)[0] > 0
        s.note = ("tied for the highest success rate" if tied and s.success == best.success else
                  "highest success rate" if s is best else
                  "significantly below the best" if behind else "not distinguishable from the best")
    priced = [s for s, _ in ranked if s.cost_per_success is not None]
    if len(priced) > 1:
        min(priced, key=lambda s: s.cost_per_success or 0).note += ", cheapest per success"


def gap(pairs: list[tuple[Tally, Tally]]) -> float:
    """How much higher the success rate of the first report is, over the same groups."""
    first, second = zip(*pairs)
    return rate(first) - rate(second)


def by_tag(reports: list[Report], group: Optional[str]) -> dict[str, dict[str, list[Optional[float]]]]:
    """Success for each tag. A tag such as `level:2` gets its own table for `level`."""
    kinds: dict[str, dict[str, list[Optional[float]]]] = {}
    for tag in dict.fromkeys(t for r in reports for c in r.cases for t in c.case.tags):
        kind, _, value = tag.rpartition(":")
        if kind and kind == group:
            continue
        rates = []
        for report in reports:
            runs = [r.status == "pass" for c in report.cases if tag in c.case.tags for r in c.runs if r.status != "error"]
            rates.append(statistics.fmean(runs) if runs else None)
        kinds.setdefault(kind or "tag", {})[value] = rates
    return kinds


def find_changes(old: Report, new: Report) -> dict[str, list[str]]:
    """The names of the cases with another result, by kind. Only cases that are the same in both can break or get fixed."""
    before, after = ({c.case.name: c for c in r.cases} for r in (old, new))
    lists: dict[str, list[str]] = {"Broke": [], "Fixed": [], "Also changed": [],
                                   "The test broke, so not compared": [], "Not run, so not compared": []}
    for name in before:
        if name not in after or before[name].case.to_dict() != after[name].case.to_dict():
            continue
        a, b = before[name], after[name]
        if share(a) == share(b) and a.status == b.status:
            continue
        kind = "Not run, so not compared" if not a.runs or not b.runs else \
            "The test broke, so not compared" if "error" in (a.status, b.status) else \
            "Broke" if a.status == "pass" else "Fixed" if b.status == "pass" else "Also changed"
        lists[kind].append(name)
    return lists


def describe_changes(old: Report, new: Report, old_name: str, new_name: str) -> str:
    """What is different in the second report."""
    before, after = ({c.case.name: c for c in r.cases} for r in (old, new))
    lists = {kind: [f"{n}: {count(before[n])} before, {count(after[n])} now" for n in names]
             for kind, names in find_changes(old, new).items()}
    lists["Edited, so not compared"] = [n for n in before if n in after and before[n].case.to_dict() != after[n].case.to_dict()]
    lists[f"Only in {old_name}"] = [n for n in before if n not in after]
    lists[f"Only in {new_name}"] = [n for n in after if n not in before]
    was, now = versions(old), versions(new)
    lists["Versions"] = [f"{k}: {was.get(k, 'none')} before, {now.get(k, 'none')} now"
                         for k in dict.fromkeys([*was, *now]) if was.get(k) != now.get(k)]
    lines = [f"{title}:\n" + "\n".join(f"  {i}" for i in items) for title, items in lists.items() if items]
    return "\n\n".join([f"{new_name} against {old_name}", *(lines or ["Nothing changed."])])


def share(c: CaseResult) -> float:
    return c.passed / len(c.runs) if c.runs else 0.0


def count(c: CaseResult) -> str:
    return f"{c.passed}/{len(c.runs)} runs passed"


def versions(report: Report) -> dict[str, str]:
    return next((r.run.versions for c in report.cases for r in c.runs), {})


def known(value, form: str) -> str:
    return "unknown" if value is None else form.format(value)


def markdown(rows: list[list[str]]) -> str:
    """A table that also reads well as plain text."""
    widths = [max(3, *(len(row[i]) for row in rows)) for i in range(len(rows[0]))]
    lines = ["| " + " | ".join(cell.ljust(width) for cell, width in zip(row, widths)) + " |" for row in rows]
    return "\n".join([lines[0], "| " + " | ".join("-" * width for width in widths) + " |", *lines[1:]])
