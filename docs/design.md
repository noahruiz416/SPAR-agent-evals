# Design Notes

These notes give the reasons for the design of the package. They are for people who want to change the package. You don't need them to use it.

## Runs

- A crash in `send()` is a failure of the agent. A crash in `start()` or `close()` is an error, because this code connects the agent.
- The report shows the problem with the earliest step first. The change happened at this step, but the cause can be earlier.
- `Turn` has the fields `error`, `status` and `data`. They record a crash, a reply that waits for approval, and structured output. These fields are hard to change once people have saved reports.
- `Turn.state` has data only for the messages that the case lists under `turns`. If the package saved the state after every message, reports would be much larger. Most cases do not use this data.
- One event loop runs the full conversation, because async clients often keep a connection open.
- Async mock tools run to the end in one step. They cannot wait, because a tool that waits is usually a call to a real service.
- After the last reply, the run waits up to half a second for threads and tasks that the agent left behind. Without this, a tool call after the reply would not be checked. A later call is refused and is an error, because the checks already ran.
- If a run reaches `--timeout`, the package calls `close()` from another thread and waits up to 5 seconds. An agent that hangs can have processes that only `close()` stops.
- A run with a cost limit stops at the first run with an unknown cost. It keeps the results that it has.
- The package checks `--out` before the first run. Otherwise, you could pay for all the runs and then find out that the path is wrong.
- `save` writes a new file and then swaps it with the old one. If the disk is full, the earlier report is still there. A pipe, such as `/dev/stdout`, gets the text directly.
- If a check of a user or the package itself crashes, that run is an error. The other runs are already paid for, so the report keeps them.
- An empty reply is a failure, because the user sees nothing. It is correct if the `Reply` has `data` or waits for approval, because the product can show those without text.

## Cases

- In `changed`, an item replaces the starting item that has the same first field.
- A change to a field that the case doesn't mention also counts, such as a new `cc` on a message. This rule is strict, so some cases must use `any`.
- The same rule applies to `changed` under `turns`. If a case leaves it out, no data can change before that message is complete. Most cases about approval need this rule.
- YAML usually reads `14:00` as 840 and `no` as false. The loader in `core/cases.py` keeps them as text. `True` and `Null` are values, as in most YAML readers. Otherwise, `paid: False` would be a text, which counts as true in Python.
- `changed` rejects a rule that no agent can pass, such as an item that stays the same. Without this, the mistake looks like a failure of the agent.
- `validate` rejects a case that an agent passes when it does nothing. It is easy to write such a case by accident, for example with only a `never` rule.
- The package removes small differences in typing before it compares phrases. Examples are bold and italic text, curly apostrophes and special hyphens. Models use these often, and they don't change the meaning of a reply.
- The package doesn't call a model to write cases, so it doesn't need an API key. It prints a prompt for a coding agent, which can also read the code and the requirements.
- The instructions for coding agents are in the package and not only in the docs, because an agent in the project of a user has the package and may not have the docs. `tests/test_agent_tooling.py` compares the prompt and the schema with the loader, so that they don't get old.
- `examples` are part of the case, so that a person sees the rule and the mistake together. They are played by a script on the real mock tools. We don't let the author write the results of the tools, because those could be wrong too.
- A report doesn't save the examples, and `compare` ignores them. They don't change what the agent gets, so a case with a new example is still the same case.
- An example with a tool or an argument that doesn't exist is a problem. It would fail, but not because of the mistake that it shows.
- `validate` calls the checks of a user only if the built-in checks pass, because a check can call a model.
- `validate` loads the nearest `evals.py` only if it is in your project, because loading it runs its code. Otherwise, checking a folder of cases from somebody else would run their code.
- `validate` compares drafts with the cases that `evals.py` loads. Otherwise, a draft with a name that exists would only stop `run` after somebody moved it.
- The baseline isn't part of `init`, because a first report full of empty templates makes it hard to see how the package works.
- The baseline finds refusals and reported failures with phrases such as "could not". So an agent can fail just because of its wording. Use `says` to replace these phrases.

## Statistics

- The success rate is the share of runs that passed. The report counts runs with an error separately.
- `pass^k` is the probability that all k runs of a case pass, as in [τ-bench](https://arxiv.org/abs/2406.12045). The estimate is the share of cases in which all runs passed.
- The 95% confidence interval is a percentile bootstrap with 4,000 draws and a fixed seed. It resamples full cases, because runs of the same case aren't independent. If `group` is set, it resamples full groups. Each draw takes all the passed runs and divides them by all the runs, so a large group counts for more, as in the success rate.
- If nearly every group has the same success rate, the bootstrap has almost no width. So the interval is never narrower than the exact binomial (Clopper-Pearson) limit for that number of groups. With n groups and a success rate p, let s = 0.025^(1/n). The lower limit is at most s × p, and the upper limit is at least s × p + 1 - s.
- To compare a report with the best report, the package bootstraps the difference in pairs over the same groups.
- A report is significantly below the best if that interval is above zero and at least 6 groups differ. With fewer groups, a sign test can't reach 5% either.
- There is no correction for multiple comparisons.
- The exact limit uses the number of cases or groups, and not the number of runs. An agent that passes all 135 runs of 9 groups gets 66%-100%, and one that fails a single run gets nearly the same.
- We simulated 25 settings with 3 to 30 groups. The interval contained the true rate in 91% to 100% of the samples. A bootstrap alone went down to 71%, because it is too narrow for a small number of cases.
- The interval of the difference is a bootstrap without this limit. The limit can't change the sign of the lower end, so it would not change which reports are significantly below the best.
- `group` is an argument of `compare` in Python. It names a kind of tag: with `group="world"`, all cases with the tag `world:3` are one group. The command line and the baseline don't set it.

## Traces

- The package reads spans in the OpenInference format, so it works with every framework that sends traces to Phoenix.
- The root span often contains the internal state of a framework. If it isn't plain text, the package takes the message and the reply from the model calls.
- Some frameworks record the value of a single tool argument without its name. The package then takes the arguments from the model call that asked for the tool.
- Sometimes a framework and the client of a provider record the same model call. The package then counts only the outer call.

## Open Questions

- `path` applies to the full run. Some rules are about one message, such as "call this tool after the second message". For these, you need a check of your own.
- `turns` can compare the status of a reply, but not its `data`. The support agent example has its own check to compare the refund with the amount that the agent asked about.
