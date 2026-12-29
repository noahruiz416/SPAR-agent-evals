# Design Notes

These notes explain the decisions behind the package and the reason for each one. They are for people who want to change the package, so you do not need them to use it.

## Runs

- A crash inside `send()` is a failure of the agent. A crash in `start()` or `close()` is an error, because it happens in the code that connects the agent.
- The report shows the problem with the earliest step first. This is where the change happened, although the reason for it can be earlier.
- `Turn` has the fields `error`, `status` and `data`. Without them, a crash, a reply that waits for approval and structured output would be lost. These fields are hard to change once people have saved reports.
- `Turn.state` is only filled in for messages that the case lists under `turns`. Saving the state after every message would make reports much larger, and most cases do not need it.
- One event loop is used for a whole conversation, because async clients often keep a connection open.
- Async mock tools are run to the end in one step. They cannot wait for anything, because a tool that waits is usually calling a real service.
- A run with a cost limit stops at the first run whose cost is unknown, and keeps the results so far.
- `--out` is checked before the first run, since a wrong path would otherwise be found after the runs were paid for.

## Cases

- In `changed`, an item replaces the starting item that has the same first field.
- Fields that a case does not mention count as changes too, such as a `cc` on a message. This is strict, and some cases need `any` because of it.
- The same rule applies to `changed` under `turns`. If it is left out, nothing may have changed by then, which is what most cases about approval need.
- YAML normally reads `14:00` as 840 and `no` as false. The loader in `core/cases.py` keeps them as text.
- `validate` rejects a case that an agent passes without doing anything. Such a case is easy to write by accident, for example with only a `never` rule.
- Phrases are compared after small differences in typing are removed, such as bold text, curly apostrophes and special hyphens. Models use these often, and they do not change what a reply says.
- The package does not call a model to write cases, so it needs no API key. It prints a prompt for a coding agent instead, which can also read the code and the requirements.
- The baseline is not part of `init`, because a first report full of empty templates hides how the package works. It recognizes refusals and admitted failures by phrases such as "could not", so an agent can fail because of its wording. `says` replaces these phrases.

## Statistics

- The success rate is the share of runs that passed. Runs that ended in an error are counted separately.
- `pass^k` is the probability that all k runs of a case pass, as in [τ-bench](https://arxiv.org/abs/2406.12045). It is estimated by the share of cases where all of them did.
- The 95% confidence interval is a percentile bootstrap with 4,000 draws and a fixed seed. It resamples whole cases, or whole groups if `group` is set, because runs of the same case are not independent. If every group has the same success rate, the bootstrap has no width, so an exact binomial (Clopper-Pearson) bound is used instead.
- To compare a report with the best one, the difference is bootstrapped in pairs over the same groups. A report is significantly below the best if that interval is above zero and at least 6 groups differ. With fewer groups, a sign test could not reach 5% either. There is no correction for multiple comparisons.

## Traces

- Spans are read in the OpenInference format, so every framework that sends traces to Phoenix works. The root span often holds the internal state of a framework. If it is not plain text, the message and the reply are taken from the calls to the model.
- Some frameworks log the value of a single tool argument without its name. The arguments are then taken from the model call that asked for the tool.
- If a framework and the client of a provider both log the same model call, only the outer one is counted.

## Open Questions

- `path` applies to the whole run. A rule such as "this tool has to be called after the second message" still needs a check of your own.
- `turns` can compare the status of a reply, but not its `data`. The support agent example needs a check of its own to compare the amount of a refund with what was approved.
