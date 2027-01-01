# Using Traces

A trace is a record of what your agent did in a real conversation. Traces show the mistakes that happen in practice, so they are the best source for new cases. I recommend these steps:

1. List recent conversations with `agent-evals traces`.
2. Read them with `--id`. Write down each mistake in your own words.
3. Put your notes into groups. Start with the mistake that happens most often or causes the most harm.
4. Use `agent-evals draft` to make a case from one conversation.
5. Change the agent until the case passes. Keep the case, so you see if the mistake comes back.

## Phoenix

```bash
uv add --dev arize-phoenix-client       # or pip install
export PHOENIX_COLLECTOR_ENDPOINT=http://localhost:6006      # this is also the default
export PHOENIX_API_KEY=...                                  # only if your Phoenix needs one

agent-evals traces phoenix:my-project
agent-evals traces phoenix:my-project --id s-1
```

Replace `my-project` with the name of your project in Phoenix. The first `traces` command lists the conversations, with the newest at the end. The second prints a full conversation. Use `--since 2026-12-01` and `--limit 50` to select the conversations in the list.

A `?` marks the conversations to [read first](#what-the-checks-look-for):

```
s-1   2026-12-28 19:44   2 messages   What were Q3 sales?
    ? ungrounded_values: the reply has 9999, which is not in anything the agent was given
```

The package only reads from Phoenix. You need version 14.9 or later of the Phoenix server.

This works for every framework that has an [OpenInference](https://github.com/Arize-ai/openinference) instrumentation. We tested it with LangChain and Google ADK. If your agent doesn't send traces yet, this is how to set it up for LangChain:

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

Each trace contains one message and the steps the agent took to answer it. The package joins traces with the same session ID into one conversation. If there are no session IDs, each message is a separate conversation.

## Trace Files

If you use a different tracing tool, export the traces to a `.json` or `.jsonl` file. Then give the path of the file or its folder:

```bash
agent-evals traces traces/export.jsonl
```

The file can contain OpenInference spans in the format that `client.spans.get_spans(...)` returns. Or it can have one line for each message, which you can write from any log:

```json
{"session_id": "42", "time": "2026-12-02T10:00:00Z", "input": "What were the Q3 sales?", "output": "They were 4200.", "versions": {"model": "example-model"}, "steps": [{"type": "tool_call", "name": "read_sales", "input": {"quarter": "Q3"}, "output": 4200}]}
```

Only `session_id` and `input` are required. If an `input` or `output` is data and not text, the package reads it as JSON text.

- The `type` of a step is `tool_call`, `model_call` or `handoff`. Any other type is an error, because no check would look at it.
- A step can also have an `agent`, an `error`, a `started_at` and an `ended_at`.
- A model call can have `tokens_in`, `tokens_out` and `cost`.

The package lists the data that is missing from the log. This includes `tool_calls` if the model asked for a tool in a span and the tool has no span of its own. If a check uses missing data, it gives no result.

If your records have a different format, write a function to convert them. Return `None` for each record you don't want:

```python
from agent_evals.sources import FileSource

runs = FileSource("logs/", convert=lambda r: {"session_id": r["chat"], "input": r["question"], "output": r["answer"]}).fetch()
```

To read directly from another service, write a subclass of `Source` with a `_runs` method. For an example, see [`phoenix.py`](../src/agent_evals/sources/phoenix.py).

## What the Checks Look For

`agent-evals traces` puts a `?` on a conversation if one of these checks finds something:

| Check | What it finds |
| --- | --- |
| `replied` | A message without a reply or with an empty one, for example because the agent crashed |
| `tools_worked` | A tool call that failed. Read what the agent did next |
| `ungrounded_values` | A number or time that no tool and no user mentioned. The agent may have made it up or calculated it |
| `forbidden_tool`, `max_steps` | A call that breaks the limits in your `AgentSpec`. This needs `--target evals/evals.py` |

A real conversation has no expected result, so these marks only show where to look first. A conversation with a mark can be correct, and a conversation without a mark can be incorrect. For example, an agent that says "done" but does nothing gets no mark. So read some conversations without a mark too.

In Python, you can run your own checks on traces. Here the case is `None`, because a trace doesn't have one:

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

The draft contains the setup and the input. It also has an [example](writing-cases.md#test-the-case-itself) with the calls and the replies of the agent, marked `result: fail`. `expected` is empty, because the trace doesn't say what is correct. To finish the case:

1. Fill in [`expected`](writing-cases.md#answer).
2. Remove all private data, also in the example.
3. If the agent was right in this conversation, change the example to `result: pass`.
4. Check the case with `agent-evals validate evals/drafts --examples`. If your rules don't notice the mistake in the trace, this tells you.
5. Move the case to `evals/cases/`. `agent-evals run` doesn't read `evals/drafts/`.

If the agent didn't reply to every message, or the trace doesn't have the calls or their inputs, the draft has a comment with the replies in place of the example.

The setup has a `replay`. It makes each tool return the same output as in the trace, so the agent gets the same data as in the real conversation. A replay has these limits:

- If the agent makes a call that isn't in the trace, there is no output to replay. The mock tool with that name runs instead. If there is no such mock tool, the run is an error.
- A mock tool with `changes` always runs instead of the replay, because the change has to happen. Add the data for this tool to the setup. `validate` tells you if data is missing.
- The input of a call must be exactly the same as in the trace. If the trace has the same call several times, the replay gives the outputs in order, and then repeats the last one.
- The replay doesn't see changes that the agent makes in the test. A lookup after a change still returns what the trace has.
- Private data in the trace is replaced before the draft is written. The agent sees `[email 1]` and not a real address, in the messages and in the outputs. Replace each placeholder with the same fictional value everywhere in the draft, also in the `input` of the recorded calls. Otherwise, the calls no longer match.

You can also make a draft from a saved report of `agent-evals run`. It has the starting data and the calls that failed, so it has no `replay`. Copy `now` from the original case, because the report only has the real time of the run.

If you want to keep a case for a long time, replace the `replay` with data for your mock tools. The case is then easier to read, and it still works if the agent does the task with different calls.

## Private Data

The package removes private data when it reads a trace, before it shows or saves anything. The rules replace these types of data:

- Email addresses and phone numbers
- Card numbers and social security numbers
- API keys, private keys and passwords in addresses
- Passwords and keys with their name in a text, such as `API_KEY=...` or `password: ...`. After a colon, the value needs at least 8 characters and a digit
- Values with names that end in a word such as `password`, `credentials`, `secret`, `token` or `api_key`. This includes `accessToken`, `X-Api-Key` and names in a JSON text. Counts such as `tokens_in` and `max_tokens` stay

In one conversation, the same value always gets the same placeholder, so you can still understand the text. You can add your own rules:

```python
from agent_evals.sources import FileSource, redactor

FileSource("traces/", redact=redactor({"customer": r"CUST-\d+"}))
```

A rule with the name of a basic one (`secret`, `email`, `card`, `ssn` or `phone`) adds to it. It doesn't replace it.

The rules don't find everything. For example, they don't find people's names. Always read a case from a trace before you commit it.

If a session ID contains private data, the package shows it as `id-` and a code. You can use this code with `--id`. The draft doesn't include it. The package never sends traces or reports anywhere.

This only applies to traces. A report from `agent-evals run` contains everything the agent said and did, with nothing hidden.

## What an Agent Should Log

The checks can only grade what is in the trace. I recommend that your agent logs:

- The session ID and the time of each message
- The message from the user and the reply of the agent
- The input and output of every tool call, and each error as the agent saw it
- The versions of the model, the prompt and the tools
- The tokens and cost of each model call
- Feedback from the user, if there is any
