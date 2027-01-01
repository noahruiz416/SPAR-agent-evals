"""Load the Python file or module that connects an agent."""

from __future__ import annotations

import importlib
import importlib.util
import os
import sys
import traceback
from pathlib import Path
from types import ModuleType
from typing import Any, Callable, Optional

from .core import checks as builtin_checks
from .core.cases import CaseError
from .core.runner import AgentSpec
from .core.suite import Suite

TARGET = "a Python file or module that defines `agent`, `suite` and, if you have any, a list of `checks`"
DEFAULT = "evals/evals.py"
HERE = Path(__file__).parent


class BrokenTarget(Exception):
    """The Python file of the user does not load. Only their lines of the traceback are shown."""

    def __init__(self, target: str, cause: BaseException):
        shown = traceback.TracebackException.from_exception(cause)
        error: Optional[traceback.TracebackException] = shown
        while error:
            error.stack = traceback.StackSummary.from_list(
                [f for f in error.stack if not f.filename.startswith((str(HERE), "<frozen")) and "importlib" not in f.filename])
            error = error.__cause__ or error.__context__
        text = "".join(shown.format())
        hint = (" Run it from the root of your project, in the environment that has your packages."
                if isinstance(cause, ModuleNotFoundError) else "")
        super().__init__(f"{text}\nerror: could not load {target}.{hint}")


def nearest_evals(path: Path) -> Optional[str]:
    """The evals.py that belongs to a case file or folder. Loading it runs code, so it must be in the project you work in."""
    here = Path.cwd()
    project = next((f for f in [here, *here.parents] if (f / ".git").exists()), here)
    found = None
    for folder in [path.resolve(), *path.resolve().parents]:
        if found is None and (folder / "evals.py").is_file():
            found = folder / "evals.py"
        if folder == project:
            return os.path.relpath(found) if found else None
        if (folder / ".git").exists():      # another repository inside this one
            break
    return None


def load_target(target: str) -> tuple[AgentSpec, Suite, list]:
    module = import_target(target)
    for name in ("agent", "suite"):
        if not hasattr(module, name):
            raise ValueError(f"{target} does not define {name}")
    if not isinstance(module.agent, AgentSpec):
        raise ValueError(f"agent in {target} must be an AgentSpec")
    suite = module.suite if isinstance(module.suite, Suite) else Suite(list(module.suite))
    checks = getattr(module, "checks", [])
    if checks is builtin_checks:        # from `from agent_evals import checks`
        checks = []
    if not isinstance(checks, (list, tuple)):
        raise ValueError(f"checks in {target} must be a list")
    return module.agent, suite, list(checks)


def import_target(target: str) -> ModuleType:
    sys.path.insert(0, str(Path.cwd()))
    if not target.endswith(".py"):
        return load(target, lambda: importlib.import_module(target))
    path = Path(target).resolve()
    if not path.is_file():
        raise ValueError(f"there is no {target}, which should be {TARGET}")
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec and spec.loader     # there always is one for a .py file
    loader, module = spec.loader, importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = module
    load(target, lambda: loader.exec_module(module))
    return module


def load(target: str, action: Callable[[], Any]) -> Any:
    try:
        return action()
    except CaseError:       # it names the file already
        raise
    except (Exception, SystemExit) as error:    # sys.exit(0) would look like a run in which everything passed
        raise BrokenTarget(target, error) from error
