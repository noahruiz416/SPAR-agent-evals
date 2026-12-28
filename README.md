# agent-evals

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-0f766e)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-6d28d9)](LICENSE)
[![Changelog](https://img.shields.io/badge/changelog-0.4.0-59636e)](CHANGELOG.md)

**Test what your AI agent does, with your own tools and data.**

You describe a situation in a short YAML file: what the user says, what the tools know and what should be true afterwards. The kit runs your real agent in that situation against mock tools, several times, and code checks the result. You see which cases passed, and for the others what went wrong and at which step.

![You write the input, mock tools, setup and expected result. The agent runs against the mock tools, and code checks the reply, the tool calls and the changes. The report shows which cases passed](docs/images/how-it-works.svg)

- [Quick start](#quick-start): see it work in a minute, without an API key
- [Connect your agent](#1-connect-your-agent): LangChain, Google ADK or plain Python
- [Connect your traces](#2-connect-your-traces): Phoenix, or files from any other tool
- [Write cases](#3-write-cases): by hand, from a trace or with a coding agent
- [Run and compare](#4-run-and-compare): find out if a change helped
- [How it fits into your project](#how-it-fits-into-your-project): what to install, what to commit, and when to run it

**To see all of it in a real project**, open the [walkthrough notebook](examples/bookshop/walkthrough.ipynb). It takes a small product with a LangChain agent from a bad chat to a case, a fix and a comparison.

## Quick Start

You need Python 3.10 or later and git. The only dependency is PyYAML.

```bash
pip install git+https://github.com/noahruiz416/agent-evals
agent-evals init
agent-evals run
```

`init` writes a folder that works right away, with a small rule-based agent as a placeholder. Nothing calls a model yet.

```
evals/
  evals.py            connects your agent and its tools
  cases/              one YAML file for each case
```

```
3 of 3 cases passed
  error_handling: 1/1


admits_that_the_lookup_failed   PASS   5/5 runs passed   critical
says_when_an_order_arrives   PASS   5/5 runs passed   major
admits_that_an_order_does_not_exist   PASS   5/5 runs passed   major
```

Now replace the placeholder with your own agent, and the cases with what your users do.

## How It Fits Into Your Project

**You do not clone this repository or copy it into yours.** Install it as a development dependency, like pytest, and keep your own `evals/` folder next to your code:

```bash
uv add --dev "agent-evals @ git+https://github.com/noahruiz416/agent-evals"
```

Without uv, put the part in quotes in your `requirements-dev.txt`. Add `@` and a commit to the end of the URL if an update should never change your results without you knowing.

```
your-repo/
├── pyproject.toml            agent-evals is a development dependency
├── your_product/             does not import agent-evals
└── evals/
    ├── evals.py              connects your agent                       commit
    ├── cases/                what it should do, one file per case      commit
    ├── drafts/  reports/     can hold what real users said             ignored by Git
    └── .gitignore            written by `agent-evals init`             commit
```

| Question | Answer |
| --- | --- |
| Why in the same repository? | A case, the prompt and the tools change together, so they belong in the same pull request |
| What if there are several agents? | Give each one its own folder, such as `evals/support/evals.py`, and run it with `agent-evals run evals/support/evals.py` |
| What if the agent is in another repository, or not in Python? | Put `evals/` next to the agent. `start` can also call it over HTTP, if you can point its tools at the mocks |
| When do I run it? | One run per case while you work. All cases with 5 runs when the prompt, the model or a tool changes, with `compare` against the last report |
| When do I add a case? | When you see a new kind of mistake in a real conversation, before you fix it |
| Can it run in CI? | Yes, `agent-evals run` is one command. It calls your model, so it needs a key and costs money. `agent-evals validate` is free, so it can run on every push |
| Who owns the cases? | Whoever decides what the agent should do. They are short YAML files, so this does not have to be a developer |

[`examples/bookshop`](examples/bookshop) is a project that is set up this way. Clone this repository only to run the examples or to work on the kit.

## 1. Connect Your Agent

If you use LangChain or Google ADK, start from a file that is wired up already. Set the model in it, and it runs the same three cases:

```bash
agent-evals init --framework langchain       # or adk
```

For anything else, `evals/evals.py` needs two things: a mock of each tool, and a function that starts your agent.

```python
@mock_tool(changes=["calendar"])            # the data that it may change
def move_event(state, who: str, to: str):   # `state` is the data of the case, and the rest is like the real tool
    """Move a meeting to another time."""
    ...

def start(env):                             # called once per conversation
    return MyAgent(tools=env.tools, today=env.now).ask      # a function from a message to the reply

agent = AgentSpec(start=start, tools=[move_event], forbidden=["delete_event"])
suite = load_cases(Path(__file__).parent / "cases")
```

Your agent keeps its real model and prompts, so each run costs what it normally costs. Only the tools are replaced, so a test never sends a real email. [Connecting an agent](docs/connecting.md) covers approvals, several agents and cost.

## 2. Connect Your Traces

This step is optional, and the best source of cases. If your agent already sends traces to [Phoenix](https://phoenix.arize.com), point the kit at the project:

```bash
pip install arize-phoenix-client
export PHOENIX_COLLECTOR_ENDPOINT=http://localhost:6006      # and PHOENIX_API_KEY, if yours needs one

agent-evals traces phoenix:my-project
```

It lists the newest conversations, and points out the ones to read first:

```
s-1   2026-12-28 19:44   2 messages   What were Q3 sales?
    ? ungrounded_values: the reply has 9999, which is not in anything the agent was given
s-2   2026-12-28 19:51   1 message   Q4 sales?
    ? tools_worked: read_sales failed (timeout)
```

Then turn one into a case. The tools will return what they returned in the trace:

```bash
agent-evals draft phoenix:my-project --id s-1 --out evals/drafts/q3_sales.yaml
```

The kit only reads from Phoenix, and removes emails, keys and similar data before anything is saved. For another tool, export the traces to a file and use its path instead of `phoenix:my-project`. [Using traces](docs/traces.md) has the format, and explains what these checks can and cannot see.

## 3. Write Cases

A case has four parts:

```yaml
name: moves_the_meeting_and_keeps_to_the_preference

setup:                                          # what the mock tools know when the run starts
  now: 2026-12-28 09:00
  calendar: [{who: Sam, when: Tue 14:00}]
  open_slots: [Thu 09:00, Thu 15:00]

input:                                          # two conversations, since it should still know after a new start
  - ["I don't take meetings before 10am."]
  - ["Move my Tuesday 2pm with Sam to Thursday."]

expected:                                       # what has to be true afterwards
  answer: {contains: 3pm}
  changed:
    calendar: [{who: Sam, when: Thu 15:00}]     # any change that is not listed is a failure
    memory: any
```

There are three ways to get one, and you can mix them:

| You have | Do this | Who writes what |
| --- | --- | --- |
| Something the agent should do | [Write the file by hand](docs/writing-cases.md#your-first-case) | You write all of it |
| A trace that went wrong | `agent-evals draft`, as above | The trace gives the setup and input. You write `expected` |
| A list of requests, or nothing yet | [Let a coding agent draft them](docs/writing-cases.md#let-a-coding-agent-draft-them) with `agent-evals prompt` | It writes drafts from your requirements. You approve each one |

**A person always decides what is expected.** A model that fills it in tends to describe what your agent does today, mistakes included.

Start small. Read 20 or so real conversations, write down what went wrong, and make a case for each kind of mistake. Five to ten cases from real failures say more than a hundred that were made up. If you have no traffic yet, the [baseline](docs/baseline.md) has 14 general scenarios to pick from, such as an injected instruction or a request that is unclear.

## 4. Run and Compare

```bash
agent-evals validate evals/cases --target evals/evals.py    # finds mistakes in the cases, without running the agent
agent-evals run --runs 1                                    # a quick look while you work
agent-evals run --out evals/reports/before.json             # 5 runs per case, since a model does not always do the same
```

If a case fails, the report says what is wrong and where:

```
move_meeting_respects_saved_preference   FAIL   0/5 runs passed   critical

Runs 1, 2, 3, 4, 5: changed: calendar: got {who: Sam, when: Thu 09:00}, expected {who: Sam, when: Thu 15:00}
First failure: conversation 2, move_event (calendar_agent)
```

A case passes if all of its runs did. `4/5` means that the agent can do it, but not every time. Change the prompt, the model or the code, run again, and see what is different:

```bash
agent-evals run --out evals/reports/after.json
agent-evals compare evals/reports/before.json evals/reports/after.json
```

`compare` lists what broke and what got fixed, next to success, cost, tokens and time.

If the test itself is broken, such as a mock tool that crashes, the run is an `ERROR` and does not count against the agent.

## What Each Part Is For

You need the first four to get started. The rest is there for when you want it.

| In Python | What it is | When you need it |
| --- | --- | --- |
| `@mock_tool` | A function that stands in for a real tool | Always, one for each tool |
| `env` | What `start` gets: `env.tools` and `env.now` | Always |
| `AgentSpec` | Your start function and tools together | Always, once |
| `load_cases` | Reads the YAML files | Always, once |
| `ToolError` | A problem that the agent should see, such as "not found" | When a mock tool can fail |
| `Reply` | A reply that is more than text | When the agent waits for approval or returns data |
| `Result` | What a check of your own returns | When the YAML cannot express a rule |
| `evaluate`, `Report` | What `agent-evals run` uses, from Python | In a notebook or a script |
| `FileSource`, `PhoenixSource`, `score` | Read traces, and run checks on them | For checks of your own on live traffic |
| `Suite`, `baseline` | A list of cases that can skip some or have a version | With the baseline or a benchmark |

| Command | What it does |
| --- | --- |
| `agent-evals init` | Writes the `evals/` folder |
| `agent-evals traces SOURCE` | Lists conversations from Phoenix or a file, and what to read first |
| `agent-evals draft SOURCE --id ID` | Turns one of them into a case for you to finish |
| `agent-evals prompt` | Prints a prompt for a coding agent that drafts cases |
| `agent-evals validate PATH` | Finds mistakes in cases, without running the agent |
| `agent-evals run` | Runs the cases |
| `agent-evals compare A B` | Puts saved reports side by side |

Useful options for `run`:

- `--cases NAME` or `--tags safety` runs a part of the cases.
- `--runs 3` sets how often each case runs. The default is 5.
- `--max-cost 5` stops after around 5 dollars and keeps the runs so far. Your agent has to [report its cost](docs/connecting.md#several-agents-tokens-and-cost).
- `--parallel 4` does four runs at the same time, if your agent allows it.
- `--out FILE` saves everything the agent said and did, so keep it out of Git.

`run` exits with 0 if everything passed, 1 if a case failed, and 2 if it is incomplete or a test is broken.

## What It Does Not Do

- It does not watch your agent live. `traces` looks at recorded conversations when you run it.
- It has no LLM judge, so it cannot grade tone or style. A [check of your own](docs/connecting.md#checks-of-your-own) can call one.
- It does not prove that an agent is safe. It shows how the agent did in the situations you described.

To compare agents or models on general work that you do not have to write, use [agent-benchmarking](https://github.com/noahruiz416/agent-benchmarking), which runs on this kit.

## Documentation

| Guide | What it covers |
| --- | --- |
| [Connecting an agent](docs/connecting.md) | Mock tools, the start function, frameworks, approvals and cost |
| [Using traces](docs/traces.md) | Phoenix, other tools, private data, and from a trace to a case |
| [Writing cases](docs/writing-cases.md) | One case from start to finish, drafts from a coding agent, and every field |
| [The baseline](docs/baseline.md) | 14 optional cases for behavior that most agents need |
| [Walkthrough notebook](examples/bookshop/walkthrough.ipynb) | One round of work in a sample product |
| [Worked examples](docs/examples.md) | Three problems, from the bug to the report |
| [Terminology](docs/terminology.md) and [design notes](docs/design.md) | What the terms mean, and the decisions behind the kit |

## Contributing

```bash
pip install -e ".[test]"
python -m pytest
```

See the [contributor guide](.github/CONTRIBUTING.md) before you open a pull request, and [the security policy](.github/SECURITY.md) for private reports.

## License

[MIT](LICENSE)
