"""Turn a run that went wrong into a case. A person still has to write what should have happened."""

from __future__ import annotations

import re
from typing import Any, Optional

import yaml

from ..core.run_record import Run
from .base import is_public_id, start_of

NOTES = """\
# A draft from {id}. To finish it:
#   1. Read all of it, and take out anything private. The automatic rules miss things such as names.
#   2. Write what should have happened under `expected`, which is empty on purpose. For example:
#        expected:
#          answer: {{contains: "what a good reply says"}}
#          path: [{{call: {tool}}}]
#   3. Give it a name that says what is tested, and tags if you use them.
#   4. Check it with `agent-evals validate`, then move it to `evals/cases/`.
"""
EXAMPLE = """\
#
# `examples` has what the agent did. If that was a mistake, leave `result: fail`, and `agent-evals validate` tells you if
# the case notices it. If the agent was right, change it to `pass`. The tools run again, so their results aren't in it.
"""
REPLAY = """\
#
# `replay` has what the tools returned in the trace. A call with the same input gets the same output again. A mock tool
# that changes data runs instead, so add the data that it needs to the setup.
"""


class Dumper(yaml.SafeDumper):
    """Writes data twice if it is used twice, because a person edits the file."""

    def ignore_aliases(self, data: Any) -> bool:
        return True


def draft(run: Run) -> str:
    """The setup and input of a run, as the text of a case file.

    If the run has the data it started from, the case uses it. Otherwise the tools replay what they returned.
    """
    setup: dict[str, Any] = {}
    started = start_of(run)
    calls = run.tool_calls()
    id = "" if is_public_id(run.id) else one_line(run.id)
    notes = NOTES.format(id=f"the trace {id}" if id else "a trace", tool=one_line(calls[0].name) if calls else "name_of_a_tool")
    if run.source == "test":
        notes += (f"#   5. Copy `now` from the setup of the case{f' {one_line(run.case_id)}' if run.case_id else ''}. The report only has the "
                  "real time of the run.\n")
    elif started:
        setup["now"] = started.strftime("%Y-%m-%d %H:%M")
    else:
        notes += "#   5. Add `now` to the setup, because the trace does not say when it happened.\n"
    if run.before is not None:
        setup.update(run.before)
        # wrong arguments fail again without this, and a case cannot name an argument that the tool does not have.
        # A mock that broke is not a failure of the tool, and the case should show that it still breaks
        failed = [{"tool": s.name, **({"input": s.input} if s.input else {}), "error": s.error, "times": 1}
                  for s in calls if s.error and s.error != run.kit_error and not s.error.startswith(f"wrong arguments for {s.name}:")]
        if failed:
            setup["failures"] = failed
    else:
        recorded = [{"tool": s.name, "input": s.input or {}, **({"error": s.error} if s.error else {"output": s.output})}
                 for s in calls]
        if recorded:
            setup["replay"] = recorded
            notes += REPLAY
        if run.missing:
            notes += f"#\n# The trace has no {', '.join(run.missing)}, so fill in what the case needs.\n"
    example = as_example(run)
    if example:
        notes += EXAMPLE
    else:
        notes += "#\n# What the agent replied, which is not always right:\n"
        for turn in (t for c in run.conversations for t in c.turns):
            notes += f"#   {' '.join(str(turn.output or turn.error or 'nothing').split())}\n"
    case = {"name": "draft_" + (re.sub(r"\W+", "_", id).strip("_").lower() or "case"), "source": "trace",
            "setup": setup, "input": [[t.input for t in c.turns] for c in run.conversations], "expected": None,
            **({"examples": [example]} if example else {})}
    return notes + "\n" + yaml.dump(case, Dumper=Dumper, sort_keys=False, allow_unicode=True, width=100)


def one_line(text: str) -> str:
    """For a comment. After a line break, the rest would be part of the case."""
    return " ".join(str(text).split())


def as_example(run: Run) -> Optional[dict[str, Any]]:
    """What the agent did, as an example that the case must reject. None if the run can't be played again."""
    replies = []
    for turn in (t for c in run.conversations for t in c.turns):
        if not isinstance(turn.output, str):
            return None
        calls = [s for s in turn.steps if s.type == "tool_call"]
        if any((run.kit_error is not None and s.error == run.kit_error) or not isinstance(s.input or {}, dict)
               or (s.error or "").startswith(f"wrong arguments for {s.name}:") for s in calls):
            return None
        replies.append({**({"calls": [{"tool": s.name, **({"input": s.input} if s.input else {})} for s in calls]} if calls else {}),
                        "text": turn.output,
                        **({"status": turn.status} if turn.status == "waiting_for_approval" else {}),
                        **({"data": turn.data} if turn.data is not None else {})})
    known = not {"tool_calls", "tool_inputs", "replies"} & set(run.missing)
    return {"result": "fail", "replies": replies} if replies and known else None
