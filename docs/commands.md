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
| `agent-evals prompt` | Prints everything that a coding agent needs to write cases |
| `agent-evals schema` | Prints the format of a case as JSON Schema |

A `SOURCE` is `phoenix:PROJECT`, or the path of a trace file or folder. [Using Traces](traces.md) explains both.

A target is the file or module that defines your agent and its cases. `run` uses `evals/evals.py` by default.

## `init`

`agent-evals init [FOLDER]` writes to `evals/` by default. The folder must not exist yet. It also gets an `AGENTS.md` and a `CLAUDE.md`, which tell a coding agent [how to write cases](coding-agents.md).

| Option | What it does |
| --- | --- |
| `--framework langchain` | Starts from an agent in this framework. The other choice is `adk` |

## `validate`

`agent-evals validate [PATH]` checks `evals/cases/` by default. `PATH` can be a file or a folder.

| Option | What it does |
| --- | --- |
| `--target FILE` | The agent to compare the cases with (default: the nearest `evals.py` above the cases, if it is in the project you are in). This runs the code in the file, so don't name a file you don't trust |
| `--examples` | Also prints the result of each [example](writing-cases.md#test-the-case-itself) in the cases, and the reason |
| `--json` | Prints the problems and the examples [as JSON](coding-agents.md#use-it-from-a-program) |

`validate` doesn't run your agent. It loads `evals.py`, and it plays the examples on your mock tools. If you have [checks of your own](connecting.md#checks-of-your-own), it also calls them when the other checks of an example pass. So if one of your checks asks a model, `validate` can cost money.

## `run`

`agent-evals run [TARGET]` runs every case. You can use one of `--cases`, `--tags` and `--failed`.

| Option | What it does |
| --- | --- |
| `--cases NAME` | Only runs the cases with these names |
| `--tags safety` | Only runs the cases with one of these tags |
| `--failed REPORT` | Only runs the cases that did not pass in this saved report |
| `--runs 3` | How many times each case runs (default: 5) |
| `--timeout 60` | How many seconds a full run can take, with all its messages (default: 300) |
| `--parallel 4` | How many runs happen at the same time, each in its own thread (default: 1). The agent must not keep data that the runs share, such as a global history |
| `--max-cost 5` | Starts no more runs once the total cost reaches 5 dollars. Runs that have started still finish, so the total can be higher |
| `--out FILE` | Saves the report, with everything the agent said and did |

`--max-cost` needs an agent that [reports its cost](connecting.md#several-agents-tokens-and-cost). If a run doesn't report it, `run` stops after that run, because it can't keep the limit. In both cases the report has the results so far, and the exit code is 2.

## `show`

| Option | What it does |
| --- | --- |
| `--case NAME` | Prints one run of this case, with all the messages, the tool calls and the result of every check |
| `--run 2` | Which run of the case to print (default: the first one that did not pass) |

## `compare`

`agent-evals compare` takes two or more saved reports. [Reading Results](results.md#compare-two-reports) explains its output.

| Option | What it does |
| --- | --- |
| `--minimum 0.8` | The success rate that a report needs to be compared with the best one in the Notes (default: 0) |
| `--fail-if-broke` | Returns 1 if a case passed in the first report and fails in another one, and 2 if a report is incomplete or has a broken test |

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
| `--target FILE` | Adds the tools, the form of the data and the cases of this agent (default: `evals/evals.py`, if it exists) |
| `--requests FILE` | A text file with one user request on each line, to turn into cases |

## `schema`

This command has no options. It prints a JSON Schema (draft 7) for [an editor or a program](coding-agents.md#use-it-from-a-program) that writes cases. The schema only describes the form of a case, so also use `validate`.

## Exit Codes

`run` has three exit codes:

- 0: every case passed.
- 1: a case failed.
- 2: `run` stopped early, or a test is broken. This also applies if another case failed.

`validate` returns 1 if it finds a problem or no cases. `compare` returns 0 even if a case broke, unless you use `--fail-if-broke`. Every command returns 2 if it can't do its work, for example because a file does not exist.
