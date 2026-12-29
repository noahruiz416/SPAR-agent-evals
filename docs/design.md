# Design Notes

This page explains the decisions behind the kit, for people who want to change it. You do not need it to use the kit.

## Runs

- A crash inside `send()` is a failure of the agent. A crash in `start()` or `close()` is an error, because it is in the connection.
- The first problem in a report is the one with the earliest step. This is where the change happened, though the reason for it can be earlier.
- `Turn` has the fields `error`, `status` and `data`. Without them, a crash, a reply that waits for approval and structured output would be lost. Since these fields are in saved reports, they are hard to change later.
- One event loop lasts for a whole conversation, because async clients often keep a connection.
- A run with a cost limit stops at the first run whose cost is unknown, and keeps what it has.

## Cases

- In `changed`, an item replaces the starting item that has the same first field.
- Fields that a case does not mention count as changes too, such as a `cc` on a message. This is strict, so some cases need `any`.
- YAML normally reads `14:00` as 840 and `no` as false. The loader in `core/cases.py` keeps them as text.
- `validate` rejects a case that passes for an agent that does nothing. Such a case is easy to write by accident, for example with only a `never` rule.
- The kit does not call a model to write cases. It prints a prompt for a coding agent, which can also read the code and the requirements, so the kit needs no API key.
- The baseline is not part of `init`, because a first report full of empty templates hides how the kit works. It recognizes refusals and admitted failures by phrases such as "could not", so an agent can fail for its wording. `says` replaces the phrases.

## Statistics

- The success rate is the share of runs that passed. Runs that ended in an error are counted separately.
- `pass^k` is the probability that all k runs of a case pass, as in [τ-bench](https://arxiv.org/abs/2406.12045). It is estimated by the share of cases where all of them did.
- The 95% confidence interval is a percentile bootstrap with 4,000 draws and a fixed seed. It resamples whole cases, or whole groups if `group` is set, because runs of the same case are not independent. If every group has the same success rate, the bootstrap has no width. An exact binomial (Clopper-Pearson) bound is used instead.
- To compare a report with the best one, the difference is bootstrapped in pairs over the same groups. A report is significantly below the best if that interval is above zero and at least 6 groups differ. With fewer, a sign test could not reach 5% either. There is no correction for multiple comparisons.

## Traces

- Spans are read in the OpenInference format, which is the one that Phoenix uses. The root span often holds the internal state of a framework. If it is not plain text, the message and the reply come from the calls to the model.
- Some frameworks log the value of a single tool argument without its name. The arguments then come from the model call that asked for the tool.
- If a framework and the client of a provider both log the same model call, only the outer one is counted.

## Open Questions

- A case can only describe the last reply and the final state. With expectations for each turn, a check such as `asked_before_refund` could be part of the case format.
- An injected failure applies to a tool. If an agent makes two calls to the same tool at once, `times: 1` fails one of them at random. An optional filter on the arguments would fix this.
