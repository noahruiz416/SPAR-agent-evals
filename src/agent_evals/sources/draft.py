"""Turn a run that went wrong into a case. A person still has to write what should have happened."""

from __future__ import annotations

import re
from typing import Any

import yaml

from ..core.run_record import Run
from .files import start_of

NOTES = """\
# Draft from run {id}. Before this goes into the bank:
#   1. Read all of it, and take out anything private. The automatic rules miss things such as names.
#   2. Write what should have happened under `expected`. It is empty on purpose.
#   3. Set the severity, the tags and a name that says what is tested.
#   4. Check it with `agent-evals validate`.
"""


def draft(run: Run) -> str:
    """The setup and input of a run, as the text of a case file.

    If the run has the data it started from, the case uses it. Otherwise the tools replay what they returned.
    """
    setup: dict[str, Any] = {}
    started = start_of(run)
    notes = NOTES.format(id=" ".join(run.id.split()))
    if started:
        setup["now"] = started.strftime("%Y-%m-%d %H:%M")
    else:
        notes += "#   5. Add `now` to the setup, because the trace does not say when it happened.\n"
    if run.before is not None:
        setup.update(run.before)
        failed = [{"tool": s.name, "error": s.error, "times": 1} for s in run.tool_calls() if s.error]
        if failed:
            setup["failures"] = failed
    else:
        calls = [{"tool": s.name, "input": s.input or {}, **({"error": s.error} if s.error else {"output": s.output})}
                 for s in run.tool_calls()]
        if calls:
            setup["replay"] = calls
        if run.missing:
            notes += f"#   The trace has no {', '.join(run.missing)}, so fill in what the case needs.\n"
    case = {"name": "draft_" + (re.sub(r"\W+", "_", run.id).strip("_").lower() or "case"), "severity": "major",
            "tags": ["from_trace"], "source": "production", "setup": setup,
            "input": [[t.input for t in c.turns] for c in run.conversations], "expected": None}
    return notes + "\n" + yaml.safe_dump(case, sort_keys=False, allow_unicode=True, width=100)
