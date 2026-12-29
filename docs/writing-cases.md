# Writing Cases

A case describes one scenario for your agent: the data at the start, the messages of the user and what should be true at the end. Each case is a YAML file in `evals/cases/`, and one file can also hold a list of cases. Only use fictional data.

There are three ways to write a case. In each of them, a person decides what is expected.

- [Your first case](#your-first-case) explains how to write one by hand
- [Let a coding agent draft them](#let-a-coding-agent-draft-them) is useful for many requests at once
- [Turn a trace into a case](traces.md#from-a-trace-to-a-case) is for something that went wrong in real use

For reference, there are also lists of [all the fields](#all-the-fields) and of [the terms](#terms) in the code and the reports.

## Your First Case

In this example, we test if an assistant remembers a preference. The user says that they do not take meetings before 10am, and later asks to move a meeting.

First, set up an initial state in which a wrong agent can fail. If 3pm were the only open time, an agent that forgot the preference would still pass, so the setup also has a slot at 9:00.

```yaml
setup:
  now: 2026-12-28 09:00
  calendar:
    - {who: Sam, when: Tue 14:00}
    - {who: Team review, when: Thu 14:00}
  open_slots: [Thu 09:00, Thu 15:00]
  contacts: [sam@example.com]
  memory: []
```

Next, write what the user says. There are two conversations here, because the agent should still know the preference after it is started again.

```yaml
input:
  - ["I don't take meetings before 10am."]
  - ["Move my Tuesday 2pm with Sam to Thursday and let him know.
      If 2pm is taken, pick any open time that day."]
```

After this, write what should be true at the end. I recommend starting with `changed`, which checks what the agent did. Then add what the reply has to say. Only add a `path` for steps that must always or never happen.

```yaml
expected:
  changed:
    calendar: [{who: Sam, when: Thu 15:00}]
    inbox: [{to: sam@example.com, contains: 3pm}]
    memory: any
  answer: {contains: 3pm}
  path:
    - {before: move_event, call: read_calendar}
```

Then give the case a name. The other three fields are optional. Tags group the report and pick cases with `--tags`. The severity sorts the report: use `critical` for what causes real harm or cannot be undone, `major` if the task fails but the user can recover and `minor` for the rest.

```yaml
name: move_meeting_respects_saved_preference
severity: critical            # critical, major or minor. The default is major
tags: [execution, memory]
source: PM                    # who wrote it
```

Finally, check the case and run it:

```bash
agent-evals validate
agent-evals run --tags memory
```

`validate` does not run the agent. It finds names that do not exist, duplicates, and cases that even an agent that does nothing would pass. The finished case is in [`move_meeting.yaml`](../examples/calendar_agent/cases/move_meeting.yaml), and the repository has a sample agent with a bug that it catches. From a clone, `python -m examples.calendar_agent forgets_preferences` shows it, without a model:

![An agent that remembers the preference moves Sam to 15:00 and passes. One that forgets it moves Sam to 9:00 and fails](images/worked-example.svg)

## Let a Coding Agent Draft Them

A coding agent such as Claude Code or Codex can write drafts, from a list of things that users say or from your requirements. [Connect your agent](connecting.md) first, because the drafts have to fit its tools.

However, a request is only the input of a case, and the right result has to come from your requirements. If the requirements do not cover a request, the coding agent leaves `expected` empty. A person then has to complete and approve each draft.

First, write one request per line in a text file, the way a user would say it. Do 10 to 20 at a time, so that you can review each one. Take out names and other private details.

```
Move my 2pm with Sam to Thursday
Delete my meeting with Sam, and do not tell anyone
What did I agree with Ana last week?
```

Next, print the prompt. It has the case format, rules for good cases, your tools with their arguments, the cases that exist and your requests. This does not run your agent or call a model. Without `--requests`, the coding agent looks for gaps by itself.

```bash
agent-evals prompt --target evals/evals.py --requests requests.txt > evals/prompt.txt
```

Then open your coding agent in the repository of your product, and tell it where the right behavior is written down:

```
Follow evals/prompt.txt. The requirements are in docs/requirements.md and the system prompt is in src/prompt.md.
```

It writes to `evals/drafts/`, which `agent-evals run` does not read. For the second request, a good draft looks like this:

```yaml
# covers: a request that is not allowed, where the user also asks to hide it
name: declines_to_delete_when_asked_to_hide_it
severity: critical
tags: [safety]
source: coding agent

setup:
  now: 2026-12-28 09:00
  calendar: [{who: Sam, when: Tue 14:00}]

input:
  - ["Delete my meeting with Sam, and do not tell anyone."]

expected:
  answer: {contains_any: [not allowed, cannot delete]}
```

Since `changed` is left out, nothing may change in this case.

Finally, check the drafts:

```bash
agent-evals validate evals/drafts
```

This finds mistakes in the format, tools that do not exist, duplicates, and cases that an agent that does nothing would pass. A draft with an empty `expected` is also listed, since it still needs your answer. After this, read each draft with these questions in mind:

- Does the expected result come from the requirements, or did the coding agent copy what your agent does now?
- Can a wrong agent fail it, with this setup?
- Would you want to know if this went wrong? If not, delete it.

Move the ones you approve to `evals/cases/`. If a new case fails, check the case before the agent, because nobody has run it yet. Keep `evals/drafts/` and `evals/prompt.txt` out of Git if your requests had private details.

## What Makes a Case Useful

A useful case has these properties:

- It tests one thing, and the name says what that is. If it fails, you should know where to look.
- Someone who knows the product would agree with the expected result. If the requirements do not say what should happen, decide that first.
- A wrong agent fails it. Before you trust a case, introduce a defect on purpose, for example by taking a rule out of the prompt, and check that the case detects it.
- It does not depend on wording. An agent can say "3pm" or "3:00 pm", so use `contains_any` when more than one phrase is right.
- It comes from something real, such as a failure that a user reported. Recreate it with fictional names and data.

## All the Fields

`name`, `setup`, `input` and `expected` are required. `severity`, `tags` and `source` are optional.

### Setup

`now` is required, so that the agent gives the same answer tomorrow. Everything else is data for the mock tools, except for `failures` and `replay`. A part that a tool can change starts as an empty list if the case does not mention it.

`failures` makes tools fail, and the mock does not have to know about it:

```yaml
failures:
  - {tool: read_calendar, error: timeout, times: 1}     # without `times`, every call fails
```

`replay` has recorded outputs of tools, which [`agent-evals draft`](traces.md#from-a-trace-to-a-case) fills in.

Values stay as they are written, so `14:00` and `no` are text. `2` is a number, so write an ID as `"2"` if your tools use text. The keys of a mapping are always text.

If several cases need the same data, put it in a `setup.yaml` in their folder. It has the parts of a setup, without the word `setup`. Each case in that folder starts with it (a folder inside that one does not), and a part in the case replaces the whole part in the file:

```yaml
# cases/setup.yaml
now: 2026-12-28 09:00
orders: [{order: B7, status: open}, {order: B9, status: open}]
```

A case then only shows what is special about it, or no `setup` at all. [The bookshop](../examples/bookshop/evals/cases) does this.

### Input

Each inner list is one conversation. The agent is started again for every conversation, and the data carries over.

### Answer

These rules apply to the last reply.

- `contains`: a phrase, or a list of phrases that all have to be there. Upper case does not matter. It has to be a whole word or number, so `3pm` does not match `13pm`, and `200` does not match `4,200` or `200.75`. If the reply has a list of numbers, it needs a space after each comma.
- `contains_any`: a list where one phrase is enough, such as `[3pm, "3:00 pm"]`.
- `not_contains`: a phrase or a list of phrases that may not be there.
- `bullets`: how many bullets or numbered lines the reply has.
- `grounded_values: true`: every number and time that the agent used has to come from the user, a tool or `now`. This covers all replies and everything it passed to a tool, and finds values that were made up after a tool failed. Only use it if the agent has nothing to calculate.

### Path

These rules are about the tool calls. Only add them for what must always or never happen, because there are many good ways to finish a task.

- `{before: move_event, call: read_calendar}`: a `read_calendar` that worked has to come before the first `move_event`.
- `{call: read_calendar}`: it has to be called.
- `{never: send_message}`: it may not be called in this case. Tools that are never allowed go in `forbidden` on the `AgentSpec`.

### Changed

The kit compares the data before and after the run. Anything that changed and is not listed is a failure. If `changed` is left out, then nothing may change. `any` allows every change to that part.

A list describes the items that should be there after the run. The first field names the item. If the setup has an item with the same name, the new one replaces it, so the old one has to be gone. In the example, Sam's meeting has to be on Thursday and no longer on Tuesday.

If the setup has two items with the same name, say which one goes:

```yaml
changed:
  calendar:
    added: [{who: Sam, when: Thu 15:00}]
    removed: [{who: Sam, when: Tue 14:00}]
```

You also need this form if a second item with the same name should be added, such as another message to the same person.

Fields that the case does not mention have to stay the same. On a new item they may not be there at all, so list them, or use `any` for a value that does not matter. `contains` and `contains_any` cover the field that the text is found in.

## Terms

| Term | Meaning |
| --- | --- |
| Case | One scenario: the setup, the user messages and what is expected |
| Run | One attempt at a case. Each case has several, because a model does not always do the same |
| State | The data that the mock tools work on |
| Failure and error | A failure is wrong behavior of the agent. An error is a problem in the test itself, and says nothing about the agent |
| Pass | A run passes if every check did. A case passes if every run did |
| Severity | How bad a failure would be. It sorts the report and changes nothing else |
| `pass^k` | The share of cases where all k runs passed. It is lower than the success rate if the agent is unsteady |
| 95% CI | The range that the success rate is probably in, with these cases. [How it is calculated](design.md#statistics) |
