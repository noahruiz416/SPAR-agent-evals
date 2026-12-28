"""The command line, for CI and for coding agents.

Exit codes: 0 if the release rule passes, 1 if it is blocked, 2 if the kit or the setup broke.
"""

from __future__ import annotations

import argparse
import importlib
import importlib.util
import json
import sys
import traceback
from pathlib import Path
from types import ModuleType
from typing import Optional, Sequence

from .core.cases import CaseError, read_cases
from .core.compare import compare
from .core.environment import Environment
from .core.report import Report
from .core.runner import AgentSpec, evaluate
from .core.suite import Suite
from .sources import FileSource, draft

TARGET = "a Python file or module that defines `agent`, `suite` and, if you have any, a list of `checks`"


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.run(args)
    except (ValueError, OSError) as error:      # a mistake in a file or an option, so the message is enough
        print(f"error: {error}", file=sys.stderr)
    except Exception:
        traceback.print_exc()
    return 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="agent-evals", description="Describe, run and score tests for any agent.")
    commands = parser.add_subparsers(required=True, metavar="command")

    run = commands.add_parser("run", help="run the cases and say if the release is blocked")
    run.add_argument("target", nargs="?", default="evals.py", help=TARGET + " (default: evals.py)")
    run.add_argument("--tags", nargs="+", default=[], help="only run cases with one of these tags")
    run.add_argument("--runs", type=int, default=5, help="runs per case (default: 5)")
    run.add_argument("--timeout", type=float, default=300, help="seconds per run (default: 300)")
    run.add_argument("--parallel", type=int, default=1, help="runs at the same time (default: 1)")
    run.add_argument("--max-cost", type=float, help="stop after about this many dollars")
    run.add_argument("--major-pass-rate", type=float, default=0.8, help="share of runs a major case needs (default: 0.8)")
    run.add_argument("--out", type=Path, help="save the report as JSON, with everything the agent said and did")
    run.set_defaults(run=run_command)

    side = commands.add_parser("compare", help="put two or more saved reports side by side")
    side.add_argument("reports", nargs="+", type=Path)
    side.add_argument("--minimum", type=float, default=0, help="success rate needed to be ranked (default: 0)")
    side.set_defaults(run=compare_command)

    check = commands.add_parser("validate", help="check that cases are complete, fit the agent and are not duplicates")
    check.add_argument("path", type=Path, help="a case file or a folder")
    check.add_argument("--target", help="also check the cases against the tools of this agent, without running it. " + TARGET)
    check.set_defaults(run=validate_command)

    sketch = commands.add_parser("draft", help="turn a trace into a case that a person can finish")
    sketch.add_argument("trace", type=Path, help="a trace file, see docs/traces.md")
    sketch.add_argument("--id", help="which run to use, if the file has more than one")
    sketch.add_argument("--out", type=Path, help="write the case here, and never over a file that exists")
    sketch.set_defaults(run=draft_command)

    guide = commands.add_parser("instructions", help="print the instructions for a coding agent that writes cases")
    guide.set_defaults(run=lambda args: print((Path(__file__).parent / "instructions.md").read_text(encoding="utf-8")) or 0)
    return parser


def run_command(args: argparse.Namespace) -> int:
    agent, suite, checks = load_target(args.target)
    if args.tags:
        suite = suite.only(args.tags)
        if not suite.cases:
            raise ValueError(f"no case has the tag {' or '.join(args.tags)}")
    report = evaluate(agent, suite, args.runs, args.timeout, checks, args.major_pass_rate, args.max_cost, args.parallel,
                      on_run=lambda case, r: print(f"{r.status:5} {case.name} {r.run.attempt}", file=sys.stderr, flush=True))
    report.only = args.tags
    if args.out:
        report.save(args.out)
    print(report)
    return 2 if report.kit_broke() else 0 if report.can_release() else 1


def compare_command(args: argparse.Namespace) -> int:
    if len(args.reports) < 2:
        raise ValueError("compare needs at least two reports")
    names = [p.stem for p in args.reports]
    if len(set(names)) < len(names):
        names = [str(p) for p in args.reports]
    print(compare([Report.load(p) for p in args.reports], names, args.minimum))
    return 0


def validate_command(args: argparse.Namespace) -> int:
    agent = load_target(args.target)[0] if args.target else None
    problems, seen, count = [], {}, 0
    for file, case in read_cases(args.path):
        count += 1
        if isinstance(case, CaseError):
            problems.append(str(case))
            continue
        for kind, key in (("name", case.name), ("setup and input", json.dumps([case.setup, case.input], sort_keys=True))):
            if (kind, key) in seen:
                problems.append(f"{file}: case {case.name!r} has the same {kind} as {seen[kind, key]}")
            seen.setdefault((kind, key), f"{case.name!r} in {file}")
        if agent:
            try:
                Environment(case, agent.tools, agent.forbidden)
            except (ValueError, TypeError) as error:
                problems.append(f"{file}: case {case.name!r}: {error}")
    print("\n".join([*dict.fromkeys(problems), f"{count} cases, {len(dict.fromkeys(problems))} problems"]))
    return 1 if problems or not count else 0


def draft_command(args: argparse.Namespace) -> int:
    runs = FileSource(args.trace).fetch(filter=lambda run: args.id in (None, run.id))
    if len(runs) != 1:
        raise ValueError(f"no run {args.id} in {args.trace}" if not runs
                         else f"pick one with --id: {', '.join(r.id for r in runs)}")
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8") as file:
            file.write(draft(runs[0]))
        print(f"wrote {args.out}. Fill in what should have happened, and take out anything private.")
    else:
        print(draft(runs[0]))
    return 0


def load_target(target: str) -> tuple[AgentSpec, Suite, list]:
    module = import_target(target)
    for name in ("agent", "suite"):
        if not hasattr(module, name):
            raise ValueError(f"{target} does not define {name}")
    if not isinstance(module.agent, AgentSpec):
        raise ValueError(f"agent in {target} must be an AgentSpec")
    suite = module.suite if isinstance(module.suite, Suite) else Suite(list(module.suite))
    return module.agent, suite, list(getattr(module, "checks", []))


def import_target(target: str) -> ModuleType:
    sys.path.insert(0, str(Path.cwd()))
    if not target.endswith(".py"):
        return importlib.import_module(target)
    path = Path(target).resolve()
    if not path.is_file():
        raise ValueError(f"there is no {target}, which should be {TARGET}")
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = module
    spec.loader.exec_module(module)
    return module


if __name__ == "__main__":
    raise SystemExit(main())
