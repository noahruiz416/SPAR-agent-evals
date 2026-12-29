# Commands

This page lists every command of `agent-evals`, with its options and exit codes. `agent-evals COMMAND --help` prints the same information, and `agent-evals --version` prints the version.

| Command | What it does |
| --- | --- |
| `agent-evals init` | Writes the `evals/` folder |
| `agent-evals validate` | Finds mistakes in the cases, without running the agent |
| `agent-evals run` | Runs the cases |
| `agent-evals show REPORT` | Prints a saved report, or one run of it with `--case` |
| `agent-evals compare A B` | Shows what broke and what was fixed between saved reports |
| `agent-evals traces SOURCE` | Lists recorded conversations, or prints one with `--id` |
| `agent-evals draft SOURCE --id ID` | Turns a recorded conversation into the draft of a case |
| `agent-evals prompt` | Prints a prompt for a coding agent that drafts cases |

A `SOURCE` is `phoenix:PROJECT`, or the path of a trace file or folder. [Using Traces](traces.md) explains both.

A target is the file or module that defines your agent and its cases. `run` uses `evals/evals.py` by default.

## `init`

`agent-evals init [FOLDER]` writes to `evals/` by default. The folder must not exist yet.

| Option | What it does |
| --- | --- |
| `--framework langchain` | Starts from an agent in this framework. The other choice is `adk` |

## `validate`

`agent-evals validate [PATH]` checks `evals/cases/` by default. `PATH` can be a file or a folder.

| Option | What it does |
| --- | --- |
| `--target FILE` | The agent to compare the cases with (default: the nearest `evals.py` above the cases) |

## `run`

`agent-evals run [TARGET]` runs every case. You can use `--cases` or `--tags`, but not both.

| Option | What it does |
| --- | --- |
| `--cases NAME` | Only runs the cases with these names |
| `--tags safety` | Only runs the cases with one of these tags |
| `--runs 3` | How many times each case runs (default: 5) |
| `--timeout 60` | How many seconds a run can take (default: 300) |
| `--parallel 4` | How many runs happen at the same time, if your agent allows it (default: 1) |
| `--max-cost 5` | Stops at approximately 5 dollars, if your agent reports its cost |
| `--out FILE` | Saves the report, with everything the agent said and did |

## `show`

| Option | What it does |
| --- | --- |
| `--case NAME` | Prints one run of this case, with all the messages and tool calls |
| `--run 2` | Which run of the case to print (default: the first one that did not pass) |

## `compare`

`agent-evals compare` takes two or more saved reports.

| Option | What it does |
| --- | --- |
| `--minimum 0.8` | The success rate that a report needs to be ranked (default: 0) |

## `traces`

| Option | What it does |
| --- | --- |
| `--id ID` | Prints this conversation instead of the list |
| `--since 2026-12-01` | Leaves out conversations that ended before this time |
| `--limit 50` | The maximum number of conversations in the list (default: 20) |
| `--target FILE` | Also looks for the forbidden tools and the step limit of this agent |

## `draft`

| Option | What it does |
| --- | --- |
| `--id ID` | Which conversation to use, if there is more than one |
| `--out FILE` | Writes the draft to this file, which must not exist yet |

## `prompt`

| Option | What it does |
| --- | --- |
| `--target FILE` | Adds the tools and the cases of this agent to the prompt |
| `--requests FILE` | A text file with one user request on each line, to turn into cases |

## Exit Codes

`run` has three exit codes:

- 0: every case passed.
- 1: a case failed.
- 2: the run is not complete, or a test is broken.

`validate` returns 1 if it finds a problem or no cases. Every command returns 2 if it can't do its work, for example because a file does not exist.
