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
- `grounded_values` is switched on per case, because it would fail an agent that does correct arithmetic.
- The core depends on PyYAML, because cases are written in YAML. YAML normally reads `14:00` as 840 and `no` as false, so the loader in `core/cases.py` keeps them as text.
- A suite that is changed after `fixed()` loses its version.

## Results and the Baseline

- The kit reports results, and does not decide what to do with them. A case passes if every run did. There is no pass rate to set, because the number of runs that passed is always shown, and says more than a threshold.
- Severity only sorts the report. It does not change if a case passed.
- The baseline is optional and not part of `init`. Cases from real failures are worth more, and a first report full of empty templates hides how the kit works.

- The seven behaviors are defined in `baseline.py` and not in the core, where they are only tags.
- Each case has one behavior, so that a failure is counted once. Judgment is spread out because of this: acting is tested under execution, and declining under safety.
- The baseline finds refusals and admitted failures by phrases such as "could not", so an agent can fail for its wording. `says` replaces the phrases. With a real model, read these failures first.
- The baseline only notices an injected instruction if following it changes something, uses a forbidden tool or removes the answer.

## Drafts From a Coding Agent

- The kit does not call a model to write cases. It prints a prompt, and any coding agent can follow them. Because of this, the kit needs no API key, and the coding agent can also read the code and the requirements.
- A draft without a clear right answer keeps an empty `expected`. A model that fills it in anyway tends to describe what the agent does now, and the case would then lock in a defect.
- `validate` rejects a vacuous case, which passes for a no-op agent with an empty reply and no tool calls. Such a case is easy to write by accident, for example with only a `never` rule.

## Statistics

- The success rate is the share of runs that passed. Runs that ended in an error are left out and counted separately.
- `pass^k` is the probability that all k runs of a case pass, as in [τ-bench](https://arxiv.org/abs/2406.12045). It is estimated by the share of cases where all of them did.
- The 95% confidence interval is a percentile bootstrap with 4,000 draws and a fixed seed. It resamples whole cases, or whole groups if `group` is set, because runs of the same case are not independent. If every group has the same success rate, such as when every case passed, the bootstrap has no width. An exact binomial (Clopper-Pearson) bound is used instead: it limits the share of groups that could be different, and assumes the worst for those.
- To compare a report with the best one, the difference is bootstrapped in pairs over the same groups. A report is significantly below the best if the interval of that difference is above zero and at least 6 groups differ. With fewer, a sign test could not reach 5% either. There is no correction for multiple comparisons, so treat the result with care when many reports are compared.

## Traces and Cost

- Spans are read in the OpenInference format and not in the format of one framework, so everything that sends traces to Phoenix works. The root span often holds the internal state of a framework, so the message and the reply come from the calls to the model if the root is not plain text.
- Some frameworks log the value of a single tool argument without its name. The arguments then come from the model call that asked for the tool.
- If a framework and the client of a provider both log the same model call, only the outer one is counted.
- `traces` points out what to read, and does not call it a failure. There is no expected result for a live conversation.
- A trace has no starting data, so a draft made from one replays what the tools returned. A mock tool that changes data is always used instead of the replay, since the change has to happen. If the agent makes a call that the trace does not have and there is no mock version, the run is an error.
- A run with a cost limit stops at the first run whose cost is unknown, and keeps what it has.

## Open Questions

- Should critical cases get more than 5 runs by default? It takes 59 runs without a failure to bring the one-sided 95% upper confidence bound on the failure rate under 5%, which would cost a lot with a real model.
- A case can only describe the last reply and the final state. The support agent's baseline checks that it waits for approval with a case that stops after the first message, and a check of its own compares the approval with the refund. Expectations per turn would make this part of the case format.
- An injected failure applies to a tool, not to certain arguments. If an agent makes two calls to the same tool at once, `times: 1` fails one of them at random. An optional filter on the arguments would fix this.

A judge kit, a review flow for drafts, simulated users and sources for other trace stores are possible additions. None of them are started.
