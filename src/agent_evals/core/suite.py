"""A set of cases to run together, which remembers what was left out and why."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Iterable, Iterator, Optional, Union

from .cases import Case


@dataclass
class Suite:
    cases: list[Case] = field(default_factory=list)
    skipped: dict[str, str] = field(default_factory=dict)       # name to reason, shown in the report
    unfilled: dict[str, str] = field(default_factory=dict)      # templates that miss something, which block a release
    version: Optional[str] = None       # set by fixed(). A suite that is changed after that has no version

    def fixed(self, version: str) -> "Suite":
        """A copy that will not change anymore, such as a benchmark. `compare` refuses to mix two versions."""
        return replace(self, version=version)

    def only(self, tags: Iterable[str]) -> "Suite":
        """A copy with the cases that have at least one of the tags."""
        tags = set(tags)
        return Suite([c for c in self.cases if tags & set(c.tags)])

    def skip(self, name: str, reason: str) -> "Suite":
        """A copy without one case. The reason ends up in the report."""
        if not reason.strip():
            raise ValueError(f"skipping {name} needs a reason")
        if name not in self.unfilled and name not in [c.name for c in self.cases]:
            raise ValueError(f"there is no case called {name}")
        return Suite([c for c in self.cases if c.name != name], {**self.skipped, name: reason},
                     {n: w for n, w in self.unfilled.items() if n != name})

    def __add__(self, other: Union["Suite", Iterable[Case]]) -> "Suite":
        other = other if isinstance(other, Suite) else Suite(list(other))
        return Suite(self.cases + other.cases, {**self.skipped, **other.skipped}, {**self.unfilled, **other.unfilled})

    def __iter__(self) -> Iterator[Case]:
        return iter(self.cases)

    def __len__(self) -> int:
        return len(self.cases)
