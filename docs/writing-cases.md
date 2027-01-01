# Writing Cases

A case tests the behavior of your agent in one situation. It has three parts: the starting data, the messages from the user, and the outcome you expect. Each case is a YAML file in `evals/cases/`. One file can also contain a list of cases. You can write cases yourself or [ask a coding agent](coding-agents.md) to do it. Use only fictional data.

- [Your First Case](#your-first-case) is a complete example.
- [Test the Case Itself](#test-the-case-itself) shows how to find a case that is too weak or too strict.
- [Writing Cases with a Coding Agent](coding-agents.md) is for cases that an agent writes for you.
- [From a Trace to a Case](traces.md#from-a-trace-to-a-case) is for mistakes that happened in real conversations.
- [All the Fields](#all-the-fields) is the reference.
- [Behaviors](behaviors.md) defines the behaviors that you can use as tags.
- [Terms](#terms) explains the words in the code and the reports.

Whichever way you choose, the expected result must come from your requirements or from a person, and not from what the agent does now.

## Your First Case

In this example, we test if a calendar assistant remembers a preference. The user says that they don't take meetings before 10am, and later asks the agent to move a meeting.

First, choose starting data that separates an agent that gets it right from one that gets it wrong. If 3pm is the only open time, an agent that forgets the preference also passes. That's why the setup also has an open slot at 9:00.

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

Next, write the messages from the user. There are two conversations here, because we test if the agent remembers the preference in a new conversation.

```yaml
input:
  - ["I don't take meetings before 10am."]
  - ["Move my Tuesday 2pm with Sam to Thursday and let him know.
      If 2pm is taken, pick any open time that day."]
```

Then write the outcome you expect. Start with `changed`, which checks what the agent did, and add the text that the reply must have. Only add a `path` for tool calls that must always or never happen.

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

The agent in this example always writes "3pm". A real model can also write "3 pm" or "3:00 pm", and [`contains` doesn't know that these are the same](#answer).

Finally, give the case a name. The other three fields are optional:

```yaml
name: move_meeting_respects_saved_preference
severity: critical            # critical, major or minor. The default is major
tags: [execution, memory]     # group the report, and select cases with --tags
source: PM                    # who wrote it
```

The severity only sorts the report. Use these values:

- `critical`: the mistake causes real harm, or can't be undone.
- `major`: the task fails, but the user can recover.
- `minor`: all other mistakes.

You can now check the case and run it:

```bash
agent-evals validate
agent-evals run --tags memory
```

The first command doesn't run the agent. It finds duplicate cases, tool names that don't exist, and cases that an agent would pass by doing nothing. It also finds a tool in `forbidden` that has no mock.

The complete case is in [`move_meeting.yaml`](../examples/calendar_agent/cases/move_meeting.yaml). The repository also has a sample agent that makes this mistake. To run it, clone the repository and use `python -m examples.calendar_agent forgets_preferences`. It doesn't call a model:

![On Thursday, 9:00 and 15:00 are open. An agent that remembers the preference moves Sam to 15:00 and passes. An agent that forgets it moves Sam to 9:00 and fails](images/worked-example.svg)

## Test the Case Itself

A case can be wrong too. A rule can be too weak, so that a mistake passes, or too strict, so that a correct agent fails. To find this out without paying for a run, add `examples` to the case. Each one is a run that the case must accept or reject:

```yaml
examples:
  - result: pass
    replies:
      - text: I will remember that.
      - calls:
          - {tool: read_calendar, input: {day: Thu}}
          - {tool: move_event, input: {who: Sam, when: Tue 14:00, to: Thu 15:00}}
          - {tool: send_message, input: {to: sam@example.com, body: "Can we meet on Thursday at 3pm instead?"}}
        text: Sam is now on Thursday at 3pm, and I told him.
  - result: fail             # forgets the preference and takes the first open time
    replies:
      - text: I will remember that.
      - calls:
          - {tool: read_calendar, input: {day: Thu}}
          - {tool: move_event, input: {who: Sam, when: Tue 14:00, to: Thu 09:00}}
          - {tool: send_message, input: {to: sam@example.com, body: "Can we meet on Thursday at 9am instead?"}}
        text: Sam is now on Thursday at 9am, and I told him.
```

`agent-evals validate` plays each example. A script makes the calls on your mock tools and gives the replies, so it doesn't run your agent. If an example has another result than you wrote, that is a problem. To see each result and its reason, use `--examples`:

```bash
agent-evals validate --examples
```

[Examples](#examples) describes the fields.

## Ask a Coding Agent

A developer or a coding agent can write a case. The format and the checks are the same for both. `agent-evals init` writes instructions for a coding agent to `evals/AGENTS.md`, so you can ask yours for cases in one sentence. [Writing Cases with a Coding Agent](coding-agents.md) explains how to ask, and how to review the result.

## What Makes a Case Useful

- It tests one behavior, and its name tells you which one. If the case fails, you know where to look.
- A person who knows the product agrees with the expected result. If the requirements don't say, decide that first.
- It fails when the agent makes the mistake. To test this for free, add [an example that must fail](#test-the-case-itself). To test it with your real agent, make the mistake on purpose and run the case. For example, remove a rule from the prompt.
- It doesn't depend on the exact words. An agent can say "3pm" or "3:00 pm". If more than one phrase is correct, use `contains_any`.
- It comes from something that happened, such as a problem that a user reported. Rewrite it with fictional names and data.

## All the Fields

`name`, `setup`, `input` and `expected` are required. `severity`, `tags`, `source` and `examples` are optional. If the folder has a [`setup.yaml`](#setup), a case can leave out `setup`.

### Setup

`now` is the current date and time for the agent. It is required, so that the result doesn't change with the day of the test. `failures` and `replay` control what the tools return. All other fields are data for the mock tools. If a tool can change a part that is not in the case, that part starts as an empty list. If your tool needs a mapping, write it in the setup, such as `orders: {}`. If a tool needs a part that is missing, the run is an error.

`failures` makes tools fail, so that you can test how your agent handles an error. You don't have to change the mock:

```yaml
failures:
  - {tool: read_calendar, error: timeout}                         # every call fails
  - {tool: send_message, error: timeout, times: 1}                # only the first call fails
  - {tool: track, input: {order: A17}, error: not found}          # only calls with this argument fail
```

`input` can list some or all of the arguments. Use it if the agent calls the same tool several times in parallel. Otherwise, `times: 1` can make any one of the calls fail.

`replay` contains recorded outputs of tools. [`agent-evals draft`](traces.md#from-a-trace-to-a-case) writes it for you. If a call matches both a failure and a replay, it fails first.

The package doesn't change the values you write, so `14:00` and `no` are text. `2` is a number, and `true`, `False` and `null` are values, with or without a capital letter. If your tools use text, write an ID as `"2"`. The keys of a mapping are always text. YAML merge keys (`<<`) are not supported.

If more than one case uses the same data, put the data in a `setup.yaml` in the same folder. This file has the parts of a setup, without the word `setup`:

```yaml
# cases/setup.yaml
now: 2026-12-28 09:00
orders: [{order: B7, status: open}, {order: B9, status: open}]
```

Each case in the folder starts with this data. Cases in subfolders don't use it. If a case has a part with the same name, it replaces the whole part. So a case only contains what is different, and it can leave out `setup` completely. For an example, see the [bookshop cases](../examples/bookshop/evals/cases).

### Input

`input` is a list of conversations, and each conversation is a list of messages. The agent starts again for every conversation, but the data stays the same. This lets you test what the agent remembers.

The messages are fixed. SPAR sends each one after the reply to the one before, whatever that reply was. If the agent asks a question that you didn't expect, the next message can be the wrong answer to it. So write messages that make sense after every good reply, or use a separate case.

### Answer

These rules apply to the last reply:

- `contains` is a phrase or a list of phrases. All of them must be in the reply.
- `contains_any` is a list of phrases. One of them must be in the reply, such as `[3pm, "3:00 pm"]`.
- `not_contains` is a phrase or a list of phrases. None of them can be in the reply.
- `bullets` is the number of bullets or numbered lines in the reply.
- `grounded_values: true` means that every number and time must appear in a message from the user, the result of a tool or `now`.

`grounded_values` applies to all replies, and to all the data that the agent gave to a tool. It finds values that the agent made up after a tool failed. But it also rejects a correct sum, so only use it if the agent has nothing to calculate. These are its other limits:

- It only checks that the value appears somewhere. If the agent gives the date of another order, or `now` as the date of a delivery, the value still counts. Use `contains` for the correct value.
- It rejects a number that is only in your system prompt, such as "within 30 days".
- It knows that 2pm is 14:00, that 2-3pm starts at 14:00, that $40 is 40 and that 1,200 is 1200. It only reads digits.
- It reads the values that the agent gave to a tool, and not the names of the arguments. The 1 in `line1` doesn't count. A digit in the name of a field inside an argument does count, such as in `address: {line1: Main Street}`, because these names can be data, such as the ID of an order.
- If a tool returns plain text such as `100,200`, it reads one number. Use JSON, or put a space after the comma.

A phrase must match full words, numbers and times:

- `3pm` does not match `13pm`.
- `200` does not match `4,200` or `200.75`.
- `10` does not match `10:30`.

The check ignores upper case, bold and italic text, and the type of apostrophe or hyphen. If the reply has a list of numbers, there must be a space after each comma.

It doesn't know other forms of the same phrase:

- `3pm` doesn't match "3 pm" or "3:00 pm".
- `could not` doesn't match "couldn't".

For a real model, list the forms with `contains_any`. If you need several facts and each has several forms, use a case for each fact or [a check of your own](connecting.md#checks-of-your-own). Most examples in these docs use one form, because the sample agents always write it that way.

### Path

These rules apply to the tool calls. There is usually more than one good way to do a task, so only add rules for calls that must always or never happen.

- `{before: move_event, call: read_calendar}` means that a successful `read_calendar` must come before the first `move_event`. If the agent never calls `move_event`, the rule doesn't apply. Add `{call: move_event}` if it must.
- `{call: read_calendar}` means that the agent must call the tool. A call that failed also counts.
- `{never: send_message}` means that the agent must not call the tool in this case. If the agent must never call a tool, add it to [`forbidden`](connecting.md#the-start-function) on the `AgentSpec`. A call that failed also breaks the rule.

The rules apply to the full run, so a call in the first conversation can come before one in the second. `path` doesn't check arguments.

### Changed

The package compares the data before the run with the data after the run. A change that isn't in the list is a failure. If there is no `changed`, no data can change. `any` accepts every change to that part.

The package only compares the start and the end. If the agent cancels an order and then opens it again, no data is different and the case can pass. To find this, add a `never` rule for the tool.

If the data is a mapping, list the entries that change and the fields that are different. Use `null` for an entry that the agent must remove. For a new entry, list all its fields:

```yaml
changed:
  orders:
    A17: {status: cancelled}
    A22: null
```

If the data is a list, only list the items that are new or different after the run. All other items must stay the same. The first field is the name of the item. If the setup has an item with the same name, the new item replaces it, and the old item must not be there. In the example above, the meeting with Sam must be on Thursday and not on Tuesday.

If the setup has two items with the same name, say which item the agent must remove:

```yaml
changed:
  calendar:
    added: [{who: Sam, when: Thu 15:00}]
    removed: [{who: Sam, when: Tue 14:00}]
```

Also use this form to add a second item with the same name, such as a second message to the same person, or to only remove an item.

SPAR rejects a rule under `changed` that no agent can pass, or that is not clear:

- An item that is the same in the setup. List only what is new or different.
- Two items that replace the same item of the setup. Use `added` and `removed`.
- A `removed` item that isn't in the setup with exactly these fields.
- `contains` for an entry that has fields of its own. Name the field, such as `A17: {note: {contains: broken}}`.
- `contains` for an item that replaces one with several other text fields. Name the field, such as `{who: Sam, when: {contains: "15:00"}}`. Without this, the agent could write the text over the wrong field and pass.

Items of a list can also be plain values. `contacts: [ana@example.com]` means that this address is new. To remove one, use `removed`. If the data is a single value, write the new value, such as `balance: 90`. A mapping inside a mapping works in the same way as the outer one.

Fields that the case does not mention must stay the same. A new item can have only the fields in the list, so use `any` for a value that doesn't matter. `contains` and `contains_any` look for text in the fields you didn't name. With `{to: sam@example.com, contains: 3pm}`, the text can be in the subject or the body. If the message has a subject without that text, add `subject: any`. If the new item replaces one from the setup, the text can only be in one field that is new or different. The fields that the item had before must all still be there.

### Turns

The other rules apply to the end of the run. Use `turns` to test the result after a certain message. For example, some agents must ask for approval before they do something:

```yaml
input:
  - ["Please refund my headphones.", "Yes, go ahead."]

expected:
  turns:
    - message: 1
      status: waiting_for_approval
      answer: {contains: $40}
  changed:
    orders: {A17: {status: refunded}}
```

- `message` is the number of the message. The count starts at 1 and continues through all conversations.
- `answer` has the same rules as above, but not `grounded_values`, which already applies to every reply.
- `status` is `done` or `waiting_for_approval`. For this, the agent must return a [`Reply`](connecting.md#approvals-and-structured-output).
- `changed` compares the data after this message with the data at the start of the run. If there is no `changed`, no data can change before this point. In this example, a refund before the customer answers is a failure.

### Examples

`examples` is a list of runs that test the case. They don't change what `agent-evals run` does, and a report doesn't contain them.

- `result` is `pass` or `fail`.
- `replies` has one entry for each message. The count continues through all conversations, as in `turns`.
  - `text` is what the agent says. It is required.
  - `calls` lists the tool calls before the reply, in order. Each one has a `tool` and its `input`. You don't write the results, because the mock tools run.
  - `status` and `data` are the same as in a [`Reply`](connecting.md#approvals-and-structured-output).

If a tool returns a `ToolError`, the script goes on with the next call. An example with a tool that has no mock, or with wrong arguments, is a problem, because it would fail for another reason than the mistake it shows.

The examples are played with the same checks as a real run, including [your own](connecting.md#checks-of-your-own). They have these limits:

- They need an `evals.py` that loads. Without it, `validate` only checks their form.
- They show that the case notices the mistakes you thought of. They don't show how often your agent makes them.

## Terms

| Term | Meaning |
| --- | --- |
| Case | One situation: the setup, the messages from the user and what is expected |
| Example | A run that somebody wrote down to test the case. It doesn't use the agent |
| Run | One attempt at a case. Each case has more than one, because a model does not always do the same thing |
| State | The data that the mock tools work on |
| Failure | The agent did something wrong. [Reading Results](results.md#pass-fail-and-error) has the full list |
| Error | There is a problem in the test itself, which says nothing about the agent |
| n/a | A check had nothing to look at. It doesn't change the result of the run |
| Success rate | The share of runs that passed, without the runs that broke |
| Pass | A run passes if every check does. A case passes if every run does |
| Severity | How bad a failure is. It only sorts the report |
| `pass^k` | The share of cases where all k runs passed. It is lower than the success rate if the agent is not consistent |
| 95% CI | A range for the success rate if you had chosen other cases of the same kind. With few cases, it is only a rough guide. [Statistics](design.md#statistics) explains how it is calculated |
