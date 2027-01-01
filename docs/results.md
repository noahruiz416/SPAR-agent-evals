# Reading Results

This page explains what each result means, how to tell a real improvement from noise, and how to use SPAR in CI. It is for developers who act on a report.

- [Pass, Fail and Error](#pass-fail-and-error)
- [What the Report Shows](#what-the-report-shows)
- [Compare Two Reports](#compare-two-reports)
- [Is It a Real Improvement?](#is-it-a-real-improvement)
- [Use It in CI](#use-it-in-ci)

## Pass, Fail and Error

A failure is a mistake of the agent. An error is a problem in the test, which says nothing about the agent.

| What happened in a run | Result of the run |
| --- | --- |
| Every check that applies passed | `PASS` |
| A check failed | `FAIL` |
| The agent crashed while it answered, also because of an error from the model provider that it didn't handle | `FAIL` |
| The agent didn't catch a `ToolError` | `FAIL` |
| The reply was empty, without `data` and without the status `waiting_for_approval` | `FAIL` |
| The run reached `--timeout` while the agent was answering. The limit is for the full run, with all its messages | `FAIL` |
| Your code raised `KitError`, for example because the model provider is down | `ERROR` |
| `start()` or `close()` crashed, or the run reached `--timeout` in one of them | `ERROR` |
| The agent called a tool in the background more than half a second after its last reply, while other runs were still going | `ERROR` |
| A mock tool or a check of your own crashed, or a check returned a status that doesn't exist | `ERROR` |
| The agent returned something other than text or a valid `Reply`, such as `None` | `ERROR` |
| Your code reported a token count or cost that isn't a real amount, such as a negative number | `ERROR` |
| The agent called a tool that has no mock and isn't in `forbidden` | `ERROR` |
| The case names a tool or data that doesn't exist, or has a rule under `changed` that no agent can pass | `ERROR` |

If a run has both a failure and an error, it is an error. SPAR doesn't repeat a run that failed or broke.

A check with nothing to look at gives n/a, which doesn't change the result of the run. In a test, this happens if a `path` rule only has a `before` and the agent never made that call. In a trace, it also happens if the log doesn't have the data.

The result of a case depends on all its runs:

| Runs | Result of the case |
| --- | --- |
| All passed | `PASS` |
| At least one failed, even if others broke | `FAIL` |
| None failed, and at least one broke | `ERROR` |
| None started, because `run` stopped early | `NOT RUN` |

If `run` stops early, a case can have only some of its runs. The result then only depends on those, so 2 of 2 is a `PASS`. The report says `Incomplete` at the top, and the exit code is 2.

"3/5 runs passed" counts all runs, also the ones that broke. The success rate in `compare` leaves out the runs that broke.

The exit code of `run` is 2 if any run broke or if `run` stopped early, even if another case failed. Otherwise, it is 1 if a case failed and 0 if every case passed.

## What the Report Shows

For each case that didn't pass, the report shows one problem for each run: the one with the earliest step. Runs with the same problem are listed together. A run can have more problems than the report shows. To see the result of every check, use `agent-evals show REPORT --case NAME`.

## Compare Two Reports

`agent-evals compare` compares each report with the first one. It only compares cases that are the same in both:

| Heading | What it lists |
| --- | --- |
| `Broke` | Cases that passed before and fail now |
| `Fixed` | Cases that failed before and pass now |
| `Also changed` | Cases that failed both times, with a different number of runs that passed |
| `The test broke, so not compared` | Cases with an error in one of the reports |
| `Not run, so not compared` | Cases without a single run in one of the reports, because `run` stopped early |
| `Edited, so not compared` | Cases with the same name but other contents |
| `Only in NAME` | Cases that one of the reports doesn't have |
| `Versions` | The `versions` from your `AgentSpec` that are different |

A case only passes if all its runs pass, so a change from 4/5 to 5/5 is already `Fixed`.

The table below the lists uses all the cases in each report, also the edited ones. For a fair comparison, use the same cases and the same `--runs`. `compare` can't see that you changed a mock tool or a check of your own. If you did, make both reports again.

These are the columns that need an explanation:

- **Success rate:** the share of runs that passed. This is not the share of cases that passed.
- **pass^k:** the share of cases in which every run passed. It goes down if you use more runs, so only compare it between reports with the same `--runs`.
- **Notes:** how the report compares with the one that has the highest success rate.

| Note | Meaning |
| --- | --- |
| `highest success rate`, `tied for the highest success rate` | The best report, which can still be the best by chance |
| `not distinguishable from the best` | The data doesn't show a difference. This doesn't prove that the two are equal |
| `significantly below the best` | At least 6 cases have a different success rate, and the 95% interval of the difference is above zero |
| `cheapest per success` | The lowest cost for each run that passed |
| `not ranked` | The run stopped early, some runs broke, or the success rate is below `--minimum` |

[Statistics](design.md#statistics) explains the calculation.

## Is It a Real Improvement?

`Fixed` and `Broke` report what happened, and not whether it would happen again. With few runs, much of it is noise. For example, take an agent that gets a case right 90% of the time:

- It passes all 5 runs only 59% of the time.
- If you compare two reports of this same agent, the case is `Fixed` 24% of the time and `Broke` 24% of the time.

A change from 0/5 to 5/5 is strong evidence for that case. A change from 4/5 to 5/5 is weak evidence.

To check a change:

1. Read the runs of each case under `Broke`, to see if the mistake is real.
2. Run the cases that changed again with more runs, for both versions, such as `--cases NAME --runs 20`. While you work on a fix, `--failed REPORT` runs only the cases that didn't pass in that report. Compare how many runs passed, such as 12/20 and 19/20, and not the headings. An agent that is right 90% of the time passes all 20 runs only 12% of the time.
3. For a claim about the agent as a whole, add more cases. More runs make the result of each case more exact, but the 95% interval mainly depends on the number of cases.

With 5 to 10 cases, `significantly below the best` is nearly out of reach, because at least 6 cases must differ. Such a small set finds specific mistakes. It can't rank two versions that are close to each other. The interval is wide with so few cases, and it is still only a rough guide. And you chose the cases yourself, so the success rate isn't an estimate of how often real users get a good answer.

Cases that are variations of each other, such as the ones from the [baseline](baseline.md), aren't independent. That makes the interval look more certain than it is.

## Use It in CI

`run` returns 1 if a single run fails. With 20 cases, 5 runs each and an agent that is right 99% of the time, all cases pass only 37% of the time. So I don't recommend blocking every push on a full run with a real model. This is one way to divide the work:

| When | Command | Cost |
| --- | --- | --- |
| Every push | `agent-evals validate` | Free, unless a [check of your own](connecting.md#checks-of-your-own) calls a model |
| A change to the prompt, the model or the tools | `agent-evals run --out evals/reports/after.json`, then `compare` with a report of the old version | Calls your model |
| Before a release | The same, with more runs | Calls your model |

- `validate` loads `evals.py` and plays the [examples](writing-cases.md#test-the-case-itself) in the cases, so install the packages of your product. It doesn't call `start`, so it needs no API key unless your code asks for one when it loads. If `evals.py` loads a folder that doesn't exist or has no cases, this is a problem, because `run` stops. If you only check `evals/drafts/`, it is a note. If `evals.py` doesn't load, `validate` prints a message and only checks the form of the cases. To make this an error, add `--target evals/evals.py`. Loading `evals.py` runs its code. Without `--target`, `validate` only loads it from the project you are in, which is the Git repository or else the current folder.
- Git ignores `evals/reports/`, so a CI job doesn't have the old report. Store the report of `main` as a private artifact, or run both versions in the job.
- To block a merge if a case broke, use `agent-evals compare OLD NEW --fail-if-broke`. It returns 1 if a case under `Broke` exists, and 2 if a report is incomplete or has a broken test. Without this option, `compare` returns 0.
- `--fail-if-broke` allows cases that already failed before. It doesn't notice a case that somebody edited or deleted, so check those lists in the review. One failed run is enough for `Broke`, so it can also [block a change because of noise](#is-it-a-real-improvement).
- To only block on the most important cases, give them a tag and use `--tags`. `run` treats every severity in the same way.
- A saved report contains the full conversations. Don't store it as a public build artifact.
