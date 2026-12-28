# Using Traces

A trace is a record of what an agent did, for example in production. The kit reads traces from `.json` and `.jsonl` files or a folder of them, since every logging tool can export to a file.

```python
from agent_evals import checks, score
from agent_evals.sources import FileSource

runs = FileSource("traces/").fetch(since="2026-12-01", limit=100)
for result in score(runs, [checks.forbidden_tools(["delete_event"]), checks.ungrounded_values]):
    if result.status == "fail":
        print(result.run.id, result.first_problem())
```

## The Format

Each line of a `.jsonl` file is one turn. Turns with the same `session_id` are joined and sorted by `time`.

```json
{"session_id": "42", "time": "2026-12-02T10:00:00Z", "input": "What were the Q3 sales?", "output": "They were 4200.", "versions": {"model": "example-model"}, "steps": [{"agent": "helper", "type": "tool_call", "name": "read_sales", "input": {"quarter": "Q3"}, "output": 4200}]}
```

A step can also have an `error`, `started_at`, `ended_at`, and a `type` of `model_call` or `handoff`. A model call can have `tokens_in`, `tokens_out` and `cost`. Runs and reports that the kit saved can be read as well.

If your logs look different, pass a function that turns one record into this format, or into `None` to leave it out: `FileSource("logs/", convert=my_function)`.

## What an Agent Should Log

- The session ID and the time of each turn
- What the user said and what the agent replied
- The name of the agent for each step, if there is more than one
- The input and output of every tool call
- Errors, as the agent saw them
- The versions of the model, the prompt and the tools
- Tokens and cost of each model call
- Feedback from the user, if there is any

If something is not in the log, it is listed in the `missing` field of the run. A check that needs it returns n/a and never passes.

## Private Data

Traces are cleaned when they are read, before anything is saved. The basic rules replace email addresses, phone numbers, card numbers, social security numbers, API keys, and values under names such as `password`. The same value gets the same placeholder, so the run still makes sense. Add your own rules like this:

```python
from agent_evals.sources import redactor

FileSource("traces/", redact=redactor({"customer": r"CUST-\d+"}))
```

These rules miss things, such as the names of people. Because of this, a person has to read a trace before it becomes a shared case. Traces and reports stay on your machine, and the kit never sends them anywhere.

## Turn a Failure Into a Case

```bash
agent-evals draft traces/log.jsonl --id 42 --out evals/drafts/q3_sales.yaml
```

The draft has the setup and the input, and `expected` is empty because a person has to write what should have happened. After that, `agent-evals validate` checks it. Keep drafts out of `evals/cases/`, because everything in that folder is run.

The case has a `replay`, which makes the tools return what they returned in the trace. A mock tool that changes data is used instead of the replay. If the agent makes a call that the trace does not have and there is no mock version of that tool, the run is reported as an error, so add a mock tool or the missing call.
