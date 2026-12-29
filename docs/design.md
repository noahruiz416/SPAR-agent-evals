# Design Notes

These notes give the reasons for the design of the package. They are for people who want to change the package. You do not have to read them to use it.

## Runs

- A crash in `send()` is a failure of the agent. A crash in `start()` or `close()` is an error, because this code connects the agent.
- The report shows the problem with the earliest step first. The change occurred at this step, but the cause can be earlier.
- `Turn` has the fields `error`, `status` and `data`. They record a crash, a reply that waits for approval, and structured output. It is difficult to change these fields after people save reports.
- `Turn.state` has data only for the messages that the case lists under `turns`. If the package saved the state after every message, reports would be much larger. Most cases do not use this data.
- One event loop runs the full conversation, because async clients frequently keep a connection open.
- Async mock tools run to the end in one step. They cannot wait, because a tool that waits is usually a call to a real service.
- A run with a cost limit stops at the first run with an unknown cost. It keeps the results that it has.
- The package checks `--out` before the first run. If it did not, you could pay for all the runs and then find that the path is incorrect.

## Cases

- In `changed`, an item replaces the starting item that has the same first field.
- A change to a field that the case does not mention is also a change, such as a new `cc` on a message. This rule is strict, so some cases must use `any`.
- The same rule applies to `changed` under `turns`. If a case does not include it, no data can change before that message is complete. Most cases about approval must have this rule.
- YAML usually reads `14:00` as 840 and `no` as false. The loader in `core/cases.py` keeps them as text.
- `validate` rejects a case that an agent passes when it does nothing. It is easy to write such a case by accident, for example with only a `never` rule.
- The package removes small differences in typing before it compares phrases. Examples are bold text, curly apostrophes and special hyphens. Models use these frequently, and they do not change the meaning of a reply.
- The package does not call a model to write cases, so it does not use an API key. It prints a prompt for a coding agent. The coding agent can also read the code and the requirements.
- The baseline is not part of `init`. A first report full of empty templates makes it difficult to see how the package works.
- The baseline finds refusals and reported failures with phrases such as "could not". An agent can thus fail because of its words. Use `says` to replace these phrases.

## Statistics

- The success rate is the share of runs that passed. The report counts runs with an error separately.
- `pass^k` is the probability that all k runs of a case pass, as in [τ-bench](https://arxiv.org/abs/2406.12045). The estimate is the share of cases in which all runs passed.
- The 95% confidence interval is a percentile bootstrap with 4,000 draws and a fixed seed. It resamples full cases, because runs of the same case are not independent. If `group` is set, it resamples full groups.
- If every group has the same success rate, the bootstrap has no width. In this case, the package uses an exact binomial (Clopper-Pearson) bound.
- To compare a report with the best report, the package bootstraps the difference in pairs over the same groups.
- A report is significantly below the best if that interval is above zero and at least 6 groups differ. With fewer groups, a sign test also cannot reach 5%.
- There is no correction for multiple comparisons.

## Traces

- The package reads spans in the OpenInference format, so it works with every framework that sends traces to Phoenix.
- The root span frequently contains the internal state of a framework. If it is not plain text, the package takes the message and the reply from the model calls.
- Some frameworks record the value of a single tool argument without its name. The package then takes the arguments from the model call that asked for the tool.
- Sometimes a framework and the client of a provider record the same model call. The package then counts only the outer call.

## Open Questions

- `path` applies to the full run. Some rules are about one message, such as "call this tool after the second message". For these rules, you must write a check of your own.
- `turns` can compare the status of a reply, but not its `data`. The support agent example has its own check to compare the refund with the approved amount.
