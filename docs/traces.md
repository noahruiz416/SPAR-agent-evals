# Using Traces

A trace is a record of what your agent did with a real user. This page explains how to find mistakes in traces and turn them into cases. I recommend working in this order:

1. List recent conversations with `agent-evals traces`.
2. Read them, and write down what went wrong in your own words.
3. Group those notes. Start with the mistake that happens most, or does the most harm.
4. Turn one example of this mistake into a case with `agent-evals draft`.
5. Fix the agent until the case passes. Keep the case, so that you notice if the mistake comes back.

## Phoenix

```bash
uv add --dev arize-phoenix-client       # or pip install
export PHOENIX_COLLECTOR_ENDPOINT=http://localhost:6006      # this is also the default
export PHOENIX_API_KEY=...                                  # only if your Phoenix needs one

agent-evals traces phoenix:my-project
```

`my-project` is the name of the project in Phoenix. `--since 2026-12-01` and `--limit 50` pick the conversations, and the newest are at the end of the list. The kit only reads from Phoenix and never writes to it. The server has to be version 14.9 or later.

This works for every framework with an [OpenInference](https://github.com/Arize-ai/openinference) instrumentation, and is tested with the ones for LangChain and Google ADK. If your agent does not send traces yet, you can set this up for LangChain with two packages and a few lines of code:

```bash
pip install arize-phoenix-otel openinference-instrumentation-langchain
```

```python
from openinference.instrumentation import using_session
from openinference.instrumentation.langchain import LangChainInstrumentor
from phoenix.otel import register

LangChainInstrumentor().instrument(tracer_provider=register(project_name="my-project"))

with using_session("the ID of the conversation"):
    graph.invoke(...)
```

Each trace is one message and what the agent did to answer it. Traces with the same session ID are joined into one conversation. Without session IDs, every message is a conversation of its own.

## Other Tools

If you use another tool, export the traces to a `.json` or `.jsonl` file, and use the path of the file or its folder:

```bash
agent-evals traces traces/export.jsonl
```

The kit can read two formats. The first is OpenInference spans, as `client.spans.get_spans(...)` returns them. The second is a simple format with one line for each message, which you can write from any log:

```json
{"session_id": "42", "time": "2026-12-02T10:00:00Z", "input": "What were the Q3 sales?", "output": "They were 4200.", "versions": {"model": "example-model"}, "steps": [{"type": "tool_call", "name": "read_sales", "input": {"quarter": "Q3"}, "output": 4200}]}
```

Only `session_id` and `input` are required. A step can also have an `agent`, an `error`, `started_at`, `ended_at`, and a `type` of `model_call` or `handoff`. A model call can have `tokens_in`, `tokens_out` and `cost`. What is not in the log is listed as missing, and a check that needs it gives no result.

In Python, a function can turn your records into this format, or into `None` to leave one out:

```python
from agent_evals.sources import FileSource

runs = FileSource("logs/", convert=lambda r: {"session_id": r["chat"], "input": r["question"], "output": r["answer"]}).fetch()
```

To read from another service directly, make a subclass of `Source` with a `_runs` method. [`phoenix.py`](../src/agent_evals/sources/phoenix.py) is an example.

## What the Checks Can See

`agent-evals traces` marks a conversation with `?` if one of these is true:

| Check | What it means |
| --- | --- |
| `replied` | A message got no reply, for example because the agent crashed |
| `tools_worked` | A tool call failed. See how the agent went on from there |
| `ungrounded_values` | The reply has a number or time that no tool and no user mentioned. It can be made up, or worked out |
| `forbidden_tool`, `max_steps` | With `--target evals/evals.py`, the limits from your `AgentSpec` |

These marks are only hints about where to look. Since there is no known right answer for a live conversation, a mark is not always a mistake, and a conversation without one can still be wrong. For example, an agent that says "done" without doing anything has no mark. Because of this, you should also read some conversations that are not marked.

You can also run your own checks on traces from Python. In this case, the check gets `None` in place of the case:

```python
from agent_evals import Result, score
from agent_evals.sources import PhoenixSource

def refund_was_small(case, run):
    big = [s for s in run.tool_calls("refund") if s.input["amount"] > 100]
    return Result("fail", "a refund over $100", big[0].id) if big else Result("pass")

for result in score(PhoenixSource("my-project").fetch(since="2026-12-01"), [refund_was_small]):
    if result.status == "fail":
        print(result.run.id, result.first_problem()[1].reason)
```

## From a Trace to a Case

```bash
agent-evals draft phoenix:my-project --id 42 --out evals/drafts/q3_sales.yaml
```

The draft contains the setup and the input, and a comment shows what the agent replied. However, `expected` is empty, because a person has to decide what should have happened. From here:

1. Fill in [`expected`](writing-cases.md#answer), and take out what is private.
2. Check it with `agent-evals validate evals/drafts`.
3. Move it to `evals/cases/`. `agent-evals run` does not read `evals/drafts/`.

The setup has a `replay`, which makes each tool return what it returned in the trace. This has two limits:

- If the agent now makes a call that is not in the trace, there is no answer to replay. The mock tool with that name runs instead. If there is none, the run is an error.
- A mock tool with `changes` always runs instead of the replay, because the change has to happen. Add the data that it needs to the setup. `validate` tells you if some is missing.

For a case that you want to keep for long, replace the replay with data for your mock tools. This is easier to read, and it still works if the agent solves the task in another way.

## Private Data

Traces are cleaned when they are read, before anything is shown or saved. The basic rules replace email addresses, phone numbers, card numbers, social security numbers, API keys, and values under names such as `password`. The same value gets the same placeholder, so the conversation still makes sense. Add your own rules like this:

```python
from agent_evals.sources import FileSource, redactor

FileSource("traces/", redact=redactor({"customer": r"CUST-\d+"}))
```

However, these rules are not perfect and miss some things, such as the names of people. Because of this, always read a case made from a trace before you commit it. A session ID that has private data in it is shown as `id-` and a code, which `--id` also accepts. The draft leaves it out. The kit never sends traces or reports anywhere.

## What an Agent Should Log

Traces are most useful if they contain the following:

- The session ID and the time of each message
- What the user said and what the agent replied
- The input and output of every tool call, and errors as the agent saw them
- The versions of the model, the prompt and the tools
- Tokens and cost of each model call
- Feedback from the user, if there is any
