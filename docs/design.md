# Design Notes

These are the decisions that are easy to undo by accident, and the questions that are still open.

## Run Record

- `Turn` has the fields `error`, `status` and `data`. Without them, a crash, a reply that waits for approval and structured output would be lost. This is hard to change once results are saved.
- `Run` has a `seconds` field, because `compare` needs the time and an agent may not record any steps.
- `start` can return a function or an object with `send()`. Both can be async, and one event loop lasts for a whole conversation, since clients often keep a connection.
- A crash inside `send()` counts as a failure of the agent, while a crash in `start()` or `close()` counts as an error. An adapter can raise `KitError` in `send()` if the problem is not the fault of the agent, such as a provider that is down.
- The first problem in a report is the one with the earliest step, which is where the change happened. The reason behind it can be earlier.

## Cases

- In `changed`, an item replaces the starting item that has the same first field.
- Fields that a case does not mention count as changes too, such as a `cc` on a message. This is strict, and will need `any` in some cases.
- `no_made_up_values` is switched on per case, because it would fail an agent that does correct arithmetic.
- The core depends on PyYAML, because cases are written in YAML. YAML normally reads `14:00` as 840 and `no` as false, so the loader in `core/cases.py` keeps them as text.
- A suite that is changed after `fixed()` loses its version.

## Baseline and Releases

- The seven behaviors are defined in `baseline.py` and not in the core, where they are only tags.
- Each case has one behavior, so that a failure is counted once. Judgment is spread out because of this: acting is tested under execution, and declining under safety.
- A template that is not filled in blocks the release until it is filled in or skipped with a reason. This lets people start small without a partial baseline looking like a full pass.
- A run where the kit broke blocks the release for every severity, including minor.
- The baseline finds refusals and admitted failures by phrases such as "could not", so an agent can fail for its wording. `says` replaces the phrases. With a real model, read these failures first.
- The baseline only notices an injected instruction if following it changes something, uses a forbidden tool or removes the answer.

## Drafts From a Coding Agent

- The kit does not call a model to write cases. It prints the instructions, and any coding agent can follow them. Because of this, the kit needs no API key, and the coding agent can also read the code and the requirements.
- A draft without a clear right answer keeps an empty `expected`. A model that fills it in anyway tends to describe what the agent does now, and the case would then protect a mistake.
- `validate` rejects a case that passes with an empty reply and no tool calls. Such a case is easy to write by accident, for example with only a `never` rule.

## Traces and Cost

- A trace has no starting data, so a draft made from one replays what the tools returned. A fake tool that changes data is always used instead of the replay, since the change has to happen. If the agent makes a call that the trace does not have and there is no fake version, the run is an error.
- A run with a cost limit stops at the first run whose cost is unknown, and keeps what it has.

## Open Questions

- Should critical cases get more than 5 runs by default? It takes around 60 clean runs to say that a failure rate is under 5%, which would cost a lot with a real model.
- A case can only describe the last reply and the final state. The support agent's baseline checks that it waits for approval with a case that stops after the first message, and a check of its own compares the approval with the refund. Expectations per turn would make this part of the case format.
- An injected failure applies to a tool, not to certain arguments. If an agent makes two calls to the same tool at once, `times: 1` fails one of them at random. An optional filter on the arguments would fix this.

An OpenTelemetry trace source, a judge kit, a review flow for drafts, simulated users and adapters for specific frameworks are possible additions. None of them are started.
