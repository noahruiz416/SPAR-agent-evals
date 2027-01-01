"""Find mistakes in cases without running the agent."""

from __future__ import annotations

import difflib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional

from .core.cases import Case, CaseError, drafting, read_cases
from .core.environment import Environment, describe
from .core.examples import Played, is_vacuous, play
from .core.runner import AgentSpec
from .target import BrokenTarget, load_target, nearest_evals


@dataclass
class Problem:
    message: str                    # complete, with the file and the case if there is one
    file: Optional[str] = None
    case: Optional[str] = None


@dataclass
class Validation:
    cases: int = 0
    problems: list[Problem] = field(default_factory=list)
    examples: list[tuple[str, str, Played]] = field(default_factory=list)       # file, case and result
    notes: list[str] = field(default_factory=list)      # worth knowing, but not wrong

    @property
    def ok(self) -> bool:
        return bool(self.cases) and not self.problems

    def add(self, message: str, file: Optional[Path] = None, case: Optional[str] = None) -> None:
        if message not in [p.message for p in self.problems]:
            self.problems.append(Problem(message, None if file is None else str(file), case))

    def to_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "cases": self.cases, "problems": [asdict(p) for p in self.problems],
                "examples": [{"file": file, "case": case, **asdict(played)} for file, case, played in self.examples],
                "notes": self.notes}

    def __str__(self) -> str:
        counts = [count(self.cases, "case"), *([count(len(self.examples), "example")] if self.examples else []),
                  count(len(self.problems), "problem")]
        return "\n".join([*(p.message for p in self.problems), ", ".join(counts)])


def count(number: int, word: str) -> str:
    return f"{number} {word}{'s' * (number != 1)}"


def validate(path: Path, named: Optional[str] = None) -> Validation:
    """Check a case file or a folder. `named` is the target that the user asked for, instead of the nearest evals.py."""
    found = Validation()
    agent: Optional[AgentSpec] = None
    own: list = []
    seen: dict[tuple[str, str], str] = {}
    drafts = "drafts" in path.resolve().parts
    unreadable, reason = None, None
    target = named or nearest_evals(path)
    try:
        if target:
            with drafting() as without:
                agent, suite, own = load_target(target)
            for text in without:
                text = f"{target}: {text}, so `agent-evals run` stops"
                if drafts:      # the first drafts are checked before there are cases
                    found.notes.append(text)
                else:
                    found.add(text)
        else:
            reason = f"there is no evals.py above {path} in the project you are in. Name it with --target"
    except CaseError as error:      # in one of the cases that evals.py loads, which can be one of these
        unreadable = str(error)
    except BrokenTarget as error:
        if named:
            raise
        reason = f"{target} does not load: {describe(error.__cause__ or error).splitlines()[0]}"
    if agent:
        for text in unmocked(agent, str(target)):
            found.add(text)
    if reason:
        found.notes.append(f"The cases were not compared with the agent, because {reason}")
    if agent and drafts:        # a draft that moves to the cases must not repeat one of them
        for known in suite:
            for pair in identity(known):
                seen[pair] = f"{known.name!r}, which {target} already has"
    for file, case in read_cases(path):
        found.cases += 1
        if isinstance(case, CaseError):
            found.add(str(case), file)
            unreadable = None
            continue
        name = f"{file}: case {case.name!r}"
        for kind, key in identity(case):
            if (kind, key) in seen:
                found.add(f"{name} has the same {kind} as {seen[kind, key]}", file, case.name)
            seen.setdefault((kind, key), f"{case.name!r} in {file}")
        if not agent:
            continue
        try:
            Environment(case, agent.tools, agent.forbidden)
        except (ValueError, TypeError) as error:
            found.add(f"{name}: {error}", file, case.name)
            continue
        for tool in agent.tools:
            absent = [part for part in tool.changes if part not in case.state]
            if absent and any(call["tool"] == tool.name for call in case.replay):
                found.add(f"{name} replays {tool.name}, which changes data, so the mock runs instead. Add {', '.join(absent)} "
                          "to the setup", file, case.name)
        if is_vacuous(case, agent, own):
            found.add(f"{name} passes for a no-op agent, which calls no tools and sends an empty reply. "
                      "Say what the reply or the result should be", file, case.name)
        for played in play(case, agent, own):
            found.examples.append((str(file), case.name, played))
            if played.problem():
                found.add(f"{name}: {played.problem()}", file, case.name)
    if unreadable:
        found.add(unreadable)
    return found


def identity(case: Case) -> list[tuple[str, str]]:
    """What two cases can't both have."""
    return [("name", case.name), ("setup and input", json.dumps([case.setup, case.input], sort_keys=True))]


def unmocked(agent: AgentSpec, target: str) -> list[str]:
    """Forbidden tools that the agent is never offered, so the check for them could not fail."""
    names = [t.name for t in agent.tools]
    return [f"{target}: forbidden names {name}, which has no mock in tools. The agent never sees it, so this check cannot fail"
            + (f". Did you mean {close[0]}?" if (close := difflib.get_close_matches(name, names, 1)) else "")
            for name in agent.forbidden if name not in names]
