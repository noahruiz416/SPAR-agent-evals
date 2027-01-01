# Changelog

Versions follow [semantic versioning](https://semver.org). Before 1.0, a minor version can change the interface.

## Unreleased

Added:

- `examples` in a case tests the case itself. Each example is a run that must pass or fail, with tool calls and replies. `agent-evals validate` plays them on the mock tools without the agent, so you see for free if a case notices a mistake. `--examples` prints each result and its reason.
- `agent-evals init` writes an `AGENTS.md` and a `CLAUDE.md`, which tell a coding agent how to write cases. For an existing folder, [copy them from the bookshop](docs/coding-agents.md#add-it-to-an-existing-project).
- [Writing Cases with a Coding Agent](docs/coding-agents.md) explains how to ask for cases, how to review them and what the agent uses.
- `agent-evals validate --json` prints the problems and the results of the examples for a program.
- `agent-evals schema` prints the format of a case as JSON Schema, for editors and structured output.
- `agent-evals run --failed REPORT` only runs the cases that did not pass in a saved report.
- A [sample product](examples/listing_scout) that uses SPAR and BOUT on the same agent. Its [analysis](examples/listing_scout/analysis.md) shows the mistakes that we found with real models.
- `agent-evals compare --fail-if-broke` returns 1 if a case broke, so you can use it to block a merge. Without the option, `compare` still returns 0.
- [Reading Results](docs/results.md) explains what counts as a failure or an error, how to tell an improvement from noise, and how to use SPAR in CI.
- [Behaviors](docs/behaviors.md) defines the seven behaviors, how SPAR checks each one and what the checks can't show.

Changed:

- `agent-evals prompt` has every field of a case, so a coding agent needs no other docs. It also shows the form of your data, your own checks and the step limit. It uses `evals/evals.py` if you leave out `--target`.
- `agent-evals draft` writes what the agent did as an example with `result: fail`, in place of a comment with its replies. If the agent was right, change it to `pass`.
- `agent-evals validate evals/drafts` finds a draft with the same name, or the same setup and input, as a case that you already have.
- `validate` only calls your own checks if the built-in ones pass. Before, it called them for every case, and a check that asks a model costs money.
- The repository is now `SPAR-agent-evals`. The package and the command are still `agent-evals`, and the old address still works.
- An empty reply is a failure, because the user sees nothing. It is still correct if the `Reply` has `data` or waits for approval.
- The 95% interval in `compare` is wider if there are few cases. Before, 1 failure in 135 runs gave 98%-100%, but no failures gave 66%-100%.
- `True`, `False` and `Null` in a case are values, the same as `true`, `false` and `null`. Before, they were text.
- A merge key (`<<`) in a case is a mistake. Before, it became a field with that name.
- A rule under `changed` that no agent can pass is a mistake, such as an item that is the same in the setup. Before, a correct agent failed.
- The descriptions of the behaviors are more exact, also in the prompt that `agent-evals prompt` prints.
- The README is shorter, and it lists the behaviors that the cases test. The walkthrough is now in [Getting Started](docs/getting-started.md), and the options are in [Commands](docs/commands.md).

Fixed:

- With `contains` for a list item that replaces another, an agent could write the text over any field and pass. Now the rule covers one field, and a case must name it if the old item has several text fields.
- A check that returned a status that doesn't exist, such as `failed`, was ignored, so the run passed. It is an error now.
- `run` waited forever after an infinite `--timeout`, `versions` that were not a mapping, or a check that called `sys.exit()`.
- A value in `versions` that JSON can't store, such as a date, lost the report after all the runs. The report now saves it as text.
- If a report can't be saved, for example because the disk is full, the earlier report at that path stays as it was.
- `score` gives an error if two checks have the same name. Before, it dropped one of them.
- Traces: the package also hides values with names such as `accessToken` and `X-Api-Key`, secrets in JSON text, and American Express numbers with spaces. Check the drafts that you made with an older version.
- `redactor` ignored a rule of yours with the name of a basic rule, such as `phone`. It now uses both.
- In the sample Listing Scout, the script for BOUT counted a request that the API refused as a failure of the model. A wrong key gave 0 of 9. It is an error now, and `--resume` runs the task again.
- `grounded_values` accepts correct replies that it rejected before: numbers from `[4200,3100]` or `north,47,83`, times such as 2-3pm, and arguments with a digit in their name, such as `line1`.
- Phrases match text in italics, such as `__3pm__`. Before, `not_contains` did not find such a phrase.
- `failures` was ignored for a call that is also in the `replay`. The call now fails first.
- `compare` listed a case that did not run as broken or fixed. With `group`, the success rate could also be outside its own interval.
- `compare` says what is different if two reports of a benchmark did not run the same cases.
- A draft from a saved report asks you for `now`. Before, it had the real time of the run. It also makes only the calls fail that failed in the report, and it leaves out a mock tool that broke.
- `evals.py` with `checks = my_check` gives a message that says that `checks` must be a list. Before, it gave a traceback.
- A trace whose `input` or `output` is data and not text, such as `{"text": "hi"}`, is read as JSON text. Before, some commands crashed on it.
- `agent-evals traces` crashed on a report in which the agent did not start, and on a `.jsonl` file with certain Unicode line separators.
- `evals.py` can contain `from agent_evals import checks`. Before, every command that loads the file crashed.
- `prompt` and `validate evals/drafts` also work if the folder `evals/cases/` doesn't exist. Git doesn't keep an empty folder. If `evals.py` loads a folder without cases, `validate` reports it as a problem for your cases, and as a note for `evals/drafts`.
- `agent-evals prompt --target` and `agent-evals validate evals/drafts` work if `evals/cases/` is empty. Before, you could not use them to write your first cases. `agent-evals run` still stops, because a run without cases must not look like a pass.
- `agent-evals validate` reports a tool in `forbidden` that has no mock in `tools`. The model does not know such a tool, so the check passed for every agent. The docs did not say this either. If you use `forbidden`, run `validate` again.
- The baseline accepts more ways to report a problem, such as "wasn't able to", and "won't" for a request that is not allowed. Before, a correct agent could fail because of its words. `compare` lists these cases as edited if one report is from an older version.
- The docs said that BOUT gives each agent the same tools, but each agent brings its own. They also said that running `evals.py` tests the setup of a framework, but this only loads the file. [Reading Results](docs/results.md#pass-fail-and-error) now also lists a reply that isn't text as an error.
- The docs were wrong about four limits. `validate` does not find a mock tool that crashes, but it does find some mistakes in the baseline file. `max_steps` does not stop the agent. The package hides private data in traces, but not in the reports of `run`.
- `run` and `validate` returned 0 if `evals.py` called `sys.exit()`, so CI passed without a single run. It is an error now.
- `validate PATH` ran the nearest `evals.py` above the cases, also in a folder outside your project. Now it only loads one from the project you are in. For others, use `--target`.
- A rule with `contains` under `changed` accepted an item that lost its other fields. Now all earlier fields must still be there.
- Changes from `false` to `0`, and added or removed entries without a value, were not noticed.
- A tool call in the background after the last reply was not checked, so the run could pass. SPAR now waits half a second for it, and a later call is an error.
- An agent that reached `--timeout` was not closed. SPAR now calls its `close()`.
- `not_contains: "4200"` did not find "4,200". `grounded_values` read two long IDs with a different last digit as the same number.
- Long replies, many empty lines or long words could keep the checks and the redaction busy for minutes. A case file with aliases could fill the memory.
- Traces: a tool that the model asked for but that has no span of its own passed `forbidden_tool`. The check now gives no result. A step with an unknown `type` is an error.
- Traces: the package also hides passwords and keys with their name in a text, `Basic` logins, and the keys of AWS sessions, npm, Slack apps and webhooks. Check the drafts that you made with an older version.
- `show` and `traces` print control characters as text, so a trace can't change what your terminal shows.
- A line break in the name of a tool could add fields to a draft.
- An error from Phoenix without a message crashed the command.

## 0.6.0

Added:

- `turns` in a case describes the correct result after a specified message. Use it for agents that must ask before they do something. Before, you had to write a check in Python for this.
- `input` in `failures` limits a failure to calls with certain arguments.
- `agent-evals show REPORT` prints a saved report again. `--case NAME` prints all the messages and tool calls of one run.
- `agent-evals traces SOURCE --id ID` prints a full conversation.
- Mock tools can be async. With `like=`, a mock of an async tool is async as well.
- The report shows the cost if every run reported its cost.
- The package removes more private data from traces: Google and Hugging Face keys, private keys, passwords in addresses and phone numbers with spaces.

Changed:

- `10` does not match "10:30" now, in the same way that `200` does not match "4,200".
- If a run stops early, the report shows `NOT RUN` for the cases that did not start. Before, it showed `N/A`.
- `contains` with an empty text is a mistake, because every reply contains it.
- A `timeout` or `max_cost` of 0 or less is a mistake.
- Older versions cannot read reports from this version. This version can read older reports.

Fixed:

- `run --out` with the path of a folder ran every case and then lost the results. The package now checks the path first. It also prints the report if it cannot save it.
- The checks did not find a phrase if the model wrote a part of it in bold, or with a special hyphen. They also did not find `$40` in "US$40".
- The package did not print a report with an emoji on a console without Unicode.
- An agent that awaits its tools crashed with every mock tool.
- `compare` gives the name of the file if the file is not a saved report.

## 0.5.0

Added:

- A [sample product](examples/bookshop) with a LangChain agent, its own `evals/` folder and a notebook that shows all the steps.
- `mock_tool(like=real_tool)` copies the arguments and the description from the real tool. It gives an error if the mock has different arguments.
- `setup.yaml` contains the starting data for every case in a folder. Before, the package read a file with this name as a case.
- A failed case shows what the agent said.
- `agent-evals validate` checks `evals/cases` if you do not name a folder. It compares cases with the nearest `evals.py` above them. It also finds a draft that does not have the data for a mock tool.

Changed:

- `agent-evals traces` lists the newest conversations of a file. Before, it listed the first ones.
- `compare` starts with the cases that broke and the cases that now pass. It has a separate list for cases in which the test itself broke. These do not count against the agent now.
- The keys of a mapping in a case are text, so a tool that gets `"17"` finds `17:` in the YAML.
- `Report.only` is now `Report.selected`. You can still read saved reports.
- `agent-evals init` writes a `.gitignore` for drafts, reports and traces.

Fixed:

- `contains: "200"` matched "4,200" and "200.75". Now it does not match them. The same change applies to `not_contains`.
- If the session IDs of two people were private data, they got the same placeholder. As a result, `draft` sometimes used the conversation of the wrong person.
- If the agent changes an item by mistake, the report shows the item one time, with the fields that are different.
- "First failure" sometimes gave the wrong call if two calls changed the same mapping.
- `PhoenixSource.fetch(limit=...)` counted messages and not conversations. `draft` then sometimes selected a conversation and did not ask which one.
- More errors now give the file and the line. Examples are a broken mock tool, and a mistake in `evals.py` or `setup.yaml`.

## 0.4.0

- Added `agent-evals traces`, which lists recorded conversations and marks the ones to read first.
- Added Phoenix as a source of traces, with `phoenix:PROJECT` on the command line and `PhoenixSource` in Python. The package can also read files with OpenInference spans.
- Added `agent-evals init --framework langchain` and `--framework adk`.
- Simplified the results. A case passes if every run passes, and the report only shows which cases passed. Removed `Report.can_release()`, `Report.blocking()`, `major_pass_rate` and `--major-pass-rate`. Use `Report.passed` and `Report.not_passed()`.
- Changed the exit code of a run that stopped early from 1 to 2, because the run is not complete.
- Changed `severity`, `tags` and `source` to optional fields of a case. Severity only sorts the report.
- Changed `init` to write three plain cases. The baseline is optional now, and its template is in [the guide](docs/baseline.md).
- Renamed `agent-evals instructions` to `agent-evals prompt`.
- Changed `since`. It now also keeps a conversation that started before that time and continued after it.
- Improved `draft`, which explains how to finish the case and shows what the agent replied.
- Fixed `ungrounded_values`, which counted the number in a placeholder such as `[email 1]`.

You can still read cases and reports from 0.3.0.

## 0.3.0

- Added `agent-evals run --cases NAME`, to run a single case again.
- Added `agent-evals --version`.
- Added `--out` to the sample agents, so that you can compare their reports.
- Added type information for editors.
- Fixed `compare`. If every run of a report broke, it gave a success rate of 0%. The success rate is now unknown.
- Fixed `compare`. It sometimes said that a report was significantly below the best after one case. Now at least 6 cases or groups must differ.
- Fixed the confidence interval when every group has the same success rate between 0% and 100%. It had no width.
- Changed the first line of a report for a part of the cases to `PASSED, but only safety was run`.

## 0.2.0

- Changed the names in the interface to standard terms for testing and statistics.
