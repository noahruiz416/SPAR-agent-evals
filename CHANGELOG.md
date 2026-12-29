# Changelog

Versions follow [semantic versioning](https://semver.org). Before 1.0, a minor version can change the interface.

## 0.6.0

Added:

- `turns` in a case describes what should be true after a certain message. This covers agents that have to ask before they do something, which needed a check in Python before.
- `input` in `failures` limits a failure to calls with certain arguments.
- `agent-evals show REPORT` prints a saved report again, and `--case NAME` prints everything that was said and done in one run.
- `agent-evals traces SOURCE --id ID` prints a whole conversation.
- Mock tools can be async. With `like=`, a mock of an async tool is async as well.
- The report shows the cost if every run reported it.
- More private data is removed from traces: Google and Hugging Face keys, private keys, passwords in addresses and phone numbers with spaces.

Changed:

- `10` is no longer found in "10:30", in the same way that `200` is not found in "4,200".
- A case that was never started because the run was cut short is shown as `NOT RUN`, and not as `N/A`.
- `contains` with an empty text is a mistake, since every reply contains it.
- A `timeout` or `max_cost` of 0 or less is a mistake.
- Reports that are saved with this version cannot be read by older ones. Older reports can still be read.

Fixed:

- `run --out` with the path of a folder ran every case and then lost the results. The path is now checked first, and the report is printed even if it cannot be saved.
- A phrase was not found if the model wrote a part of it in bold, or with a special hyphen. `$40` was not found in "US$40".
- A report with an emoji could not be printed on a console without Unicode.
- An agent that awaits its tools crashed with every mock tool.
- `compare` names the file if it is not a saved report.

## 0.5.0

Added:

- A [sample product](examples/bookshop) with a LangChain agent, its own `evals/` folder and a notebook that goes through one round of work.
- `mock_tool(like=real_tool)` takes the arguments and the description from the real tool, and complains if the mock has other arguments.
- `setup.yaml` holds the data that every case in a folder starts with. A file with this name was read as a case before.
- A failed case shows what the agent said.
- `agent-evals validate` checks `evals/cases` if you name no folder, and compares cases with the nearest `evals.py` above them. It also finds a draft that lacks the data for a mock tool.

Changed:

- `agent-evals traces` lists the newest conversations of a file. It listed the first ones before.
- `compare` starts with what broke and what got fixed. Cases where the test itself broke are listed on their own, and no longer blamed on the agent.
- The keys of a mapping in a case are text, so `17:` in the YAML is found by a tool that gets `"17"`.
- `Report.only` is now `Report.selected`. Saved reports can still be read.
- `agent-evals init` writes a `.gitignore` for drafts, reports and traces.

Fixed:

- `contains: "200"` was found in "4,200" and "200.75", and is not anymore. The same goes for `not_contains`.
- Two people whose session ID was private data got the same placeholder, so `draft` could take the chat of the wrong one.
- An item that was changed and should not have been is reported once, with the fields that are different.
- "First failure" could name the wrong call if two calls changed the same mapping.
- `PhoenixSource.fetch(limit=...)` counted messages instead of conversations. `draft` could then pick a conversation without asking which one.
- Several errors now name the file and line, such as a broken mock tool, a mistake in `evals.py` or in `setup.yaml`.

## 0.4.0

- Added `agent-evals traces`, which lists recorded conversations and points out the ones to read first.
- Added Phoenix as a source of traces, with `phoenix:PROJECT` on the command line and `PhoenixSource` in Python. Files with OpenInference spans can be read as well.
- Added `agent-evals init --framework langchain` and `--framework adk`.
- Simplified the results. A case passes if every run did, and the report only says which cases passed. `Report.can_release()`, `Report.blocking()`, `major_pass_rate` and `--major-pass-rate` are gone. Use `Report.passed` and `Report.not_passed()`.
- Changed the exit code of a run that was cut short from 1 to 2, since it is incomplete.
- Changed `severity`, `tags` and `source` to optional fields of a case. Severity only sorts the report.
- Changed `init` to write three plain cases. The baseline is optional now, and its template is in [the guide](docs/baseline.md).
- Renamed `agent-evals instructions` to `agent-evals prompt`.
- Changed `since` to keep a conversation that was still going on at that time, and not only those that started after it.
- Improved `draft`, which explains how to finish the case and shows what the agent replied.
- Fixed `ungrounded_values`, which counted the number in a placeholder such as `[email 1]`.

Cases and reports from 0.3.0 can still be read.

## 0.3.0

- Added `agent-evals run --cases NAME`, to run a single case again.
- Added `agent-evals --version`.
- Added `--out` to the sample agents, so that their reports can be compared.
- Added type information for editors.
- Fixed `compare`, which gave a report where every run broke a success rate of 0%. It is now unknown.
- Fixed `compare`, which could call a report significantly below the best after a single case. At least 6 cases or groups have to differ now.
- Fixed the confidence interval when every group has the same success rate between 0% and 100%. It had no width.
- Changed the first line of a report for a part of the cases to `PASSED, but only safety was run`.

## 0.2.0

- Changed the names in the interface to standard terms for testing and statistics.
