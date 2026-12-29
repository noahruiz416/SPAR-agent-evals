# Using Traces

A trace is a record of what your agent did in a real conversation. Since traces show which mistakes happen in practice, they are the best source for new cases. I recommend the following steps:

1. List recent conversations with `agent-evals traces`.
2. Read them with `--id`, and write down what went wrong in your own words.
3. Group your notes, and start with the mistake that happens most often or does the most harm.
4. Turn one example of it into a case with `agent-evals draft`.
5. Fix the agent until the case passes, and keep the case so that you notice if the mistake comes back.

## Phoenix

```bash
uv add --dev arize-phoenix-client       # or pip install
export PHOENIX_COLLECTOR_ENDPOINT=http://localhost:6006      # this is also the default
export PHOENIX_API_KEY=...                                  # only if your Phoenix needs one

agent-evals traces phoenix:my-project
agent-evals traces phoenix:my-project --id s-1
```

Replace `my-project` with the name of your project in Phoenix. The first command lists the conversations with the newest at the end, and the second one prints a whole conversation. You can use `--since 2026-12-01` and `--limit 50` to choose which ones are listed. The package only reads from Phoenix, and it needs server version 14.9 or later.

This works for every framework that has an [OpenInference](https://github.com/Arize-ai/openinference) instrumentation. It is tested with the ones for LangChain and Google ADK. If your agent does not send traces yet, this is what LangChain needs:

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

Each trace contains one message and what the agent did to answer it. Traces with the same session ID are joined into one conversation. Without session IDs, every message counts as its own conversation.

## Trace Files

If you use another tracing tool, export the traces to a `.json` or `.jsonl` file and use the path of the file or its folder:

```bash
agent-evals traces traces/export.jsonl
```

The file can contain OpenInference spans, as `client.spans.get_spans(...)` returns them. It can also have one line for each message, which is simple to write from any log:

```json
{"session_id": "42", "time": "2026-12-02T10:00:00Z", "input": "What were the Q3 sales?", "output": "They were 4200.", "versions": {"model": "example-model"}, "steps": [{"type": "tool_call", "name": "read_sales", "input": {"quarter": "Q3"}, "output": 4200}]}
```

Only `session_id` and `input` are required. A step can also have an `agent`, an `error`, a `started_at` and an `ended_at`. Its `type` is `tool_call`, `model_call` or `handoff`, and a model call can have `tokens_in`, `tokens_out` and `cost`. Anything that is not in the log is listed as missing, and a check that needs it gives no result.

If your records have a different format, a function can convert them. It returns `None` for records that should be left out:

```python
from agent_evals.sources import FileSource

runs = FileSource("logs/", convert=lambda r: {"session_id": r["chat"], "input": r["question"], "output": r["answer"]}).fetch()
```

To read from another service directly, write a subclass of `Source` with a `_runs` method. [`phoenix.py`](../src/agent_evals/sources/phoenix.py) is an example of this.

## What the Checks Look For

`agent-evals traces` marks a conversation with a `?` if one of these checks finds something:

| Check | What it finds |
| --- | --- |
| `replied` | A message without a reply, for example because the agent crashed |
| `tools_worked` | A tool call that failed. Read how the agent continued after it |
| `ungrounded_values` | A number or time that no tool and no user mentioned. The agent could have made it up, or calculated it |
| `forbidden_tool`, `max_steps` | A call that breaks the limits in your `AgentSpec`. This needs `--target evals/evals.py` |

A real conversation does not have an expected result to compare with, so these marks only show where to look first. A marked conversation can be fine, and one without a mark can still be wrong. For example, an agent that says "done" without doing anything is not marked. Because of this, you should also read some of the conversations without a mark.

In Python, you can run your own checks on traces. The case is `None` here, since a trace does not have one:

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

The draft contains the setup and the input, and a comment with what the agent replied. `expected` is empty, since a person has to decide what the agent should have done. To finish the case:

1. Fill in [`expected`](writing-cases.md#answer), and remove anything private.
2. Check it with `agent-evals validate evals/drafts`.
3. Move it to `evals/cases/`, since `agent-evals run` does not read `evals/drafts/`.

The setup has a `replay`, which makes each tool return what it returned in the trace. In this way the agent starts from the same data as in the real conversation. However, a replay has two limits:

- If the agent makes a call that is not in the trace, there is nothing to replay, so the mock tool with that name runs instead. If there is none, the run is an error.
- A mock tool with `changes` always runs instead of the replay, because the change has to happen. Add the data that it needs to the setup. `validate` tells you if some of it is missing.

If you want to keep a case for a long time, I recommend that you replace the `replay` with data for your mock tools. The case is then easier to read, and it still works if the agent solves the task with different calls.

## Private Data

Private data is removed from traces when they are read, before anything is shown or saved. The rules replace email addresses, phone numbers, card numbers, social security numbers, API keys, private keys, passwords in addresses, and values under names such as `password`. Within a conversation, the same value always gets the same placeholder, so the text still makes sense. You can add rules of your own:

```python
from agent_evals.sources import FileSource, redactor

FileSource("traces/", redact=redactor({"customer": r"CUST-\d+"}))
```

However, the rules miss some things, such as the names of people, so always read a case that was made from a trace before you commit it. If a session ID contains private data, it is shown as `id-` followed by a code, which `--id` also accepts, and the draft leaves it out. The package never sends traces or reports anywhere.

## What an Agent Should Log

The checks can only grade what is in the trace, so I recommend that your agent logs the following:

- The session ID and the time of each message
- What the user said and what the agent replied
- The input and output of every tool call, and errors as the agent saw them
- The versions of the model, the prompt and the tools
- The tokens and cost of each model call
- Feedback from the user, if there is any
