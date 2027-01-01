# Instructions for a Coding Agent That Writes Cases

Your task is to write test cases for an AI agent with SPAR (the package `agent-evals`). Each case is a YAML file. This text has the complete format, so you do not need other docs. If the agent of this project is connected, its tools, data and cases are at the end.

## Steps

1. Read the requirements and the prompts of the agent. They tell you what is correct. The code does not tell you this, because the code can have mistakes.
2. Read the code of the agent and its tools. This tells you what to test.
3. Read the existing cases, so that you do not write them again.
4. Write the cases to `evals/drafts/`, with one file for each case. If the person asked you to add finished cases, write them to `evals/cases/`. If `evals/cases/` has a `setup.yaml`, copy it to `evals/drafts/` first, because it only applies to its own folder.
5. Run `agent-evals validate evals/drafts --examples`. Correct each problem and run it again. This is free, because it does not run the agent or call its model.
6. [Report your work](#before-you-hand-over) to the person.

If `evals/evals.py` does not exist, run `agent-evals init`. If it still has the placeholder agent, connect the real agent first. The comments in the file explain how to do this. A mock tool is a test double that works on the state of the case in memory. Copy the names and the arguments of the real tools. Never call a real service from a mock tool.

## Rules

- Take the expected result from the requirements or from the person. If they do not give the correct result, keep `expected` empty and write the question in a comment. Do not guess. Do not copy what the agent does now.
- Never change a case only because the agent fails it. First find out which of the two is wrong.
- Do not use `agent-evals run` unless the person asked for it, because it calls the real model and can cost money.
- Make up all names, addresses and documents. Never copy real data into a case.
- Set `source: coding agent`, so that people can see who wrote the case.

## A Complete Case

```yaml
# covers: a moved meeting when the first choice is taken
name: move_meeting_to_an_open_time      # required. Says what is tested
severity: major                         # optional: critical, major (the default) or minor
tags: [execution]                       # optional. Use one of the behaviors below
source: coding agent                    # optional

setup:
  now: 2026-12-28 09:00                 # required. The date and time for the agent
  calendar: [{who: Sam, when: Tue 14:00}, {who: Team review, when: Thu 14:00}]      # data for the mock tools
  open_slots: [Thu 14:00, Thu 15:00]
  contacts: [sam@example.com]

input:                                  # required. Conversations, each a list of messages
  - ["Move my Tuesday 2pm with Sam to Thursday and let him know. If 2pm is taken, pick any open time that day."]

expected:                               # required
  answer: {contains_any: [3pm, 3 pm, "3:00 pm", "15:00"]}
  path: [{before: move_event, call: read_calendar}]
  changed:                              # a change that is not listed here is a failure
    calendar: [{who: Sam, when: Thu 15:00}]
    inbox: [{to: sam@example.com, contains_any: [3pm, 3 pm, "3:00 pm", "15:00"]}]

examples:                               # optional, but always write them. They test the case itself
  - result: pass                        # what a correct agent does
    replies:                            # one for each message
      - calls:
          - {tool: read_calendar, input: {day: Thu}}
          - {tool: move_event, input: {who: Sam, when: Tue 14:00, to: Thu 15:00}}
          - {tool: send_message, input: {to: sam@example.com, body: We now meet on Thursday at 3pm.}}
        text: Sam is now on Thursday at 3pm, and I told him.
  - result: fail                        # the mistake that this case must notice: Sam does not hear about it
    replies:
      - calls:
          - {tool: read_calendar, input: {day: Thu}}
          - {tool: move_event, input: {who: Sam, when: Tue 14:00, to: Thu 15:00}}
        text: Sam is now on Thursday at 3pm, and I told him.
```

## All the Fields

**`setup`** has `now`, the data for the mock tools, and these two settings:

- `failures: [{tool: read_calendar, error: timeout}]` makes a tool fail. `times: 1` limits it to the first call. `input: {day: Tue}` limits it to calls with these arguments.
- `replay` has recorded results of tools. Only `agent-evals draft` writes it.

If a tool can change a part that is not in the setup, that part starts as an empty list. If the folder has a `setup.yaml`, each case starts with that data, and a part in the case replaces the whole part with the same name.

**`input`** has one list for each conversation. The agent starts again for each conversation, but the data stays. Use two conversations to test memory. The messages are fixed, so each one must make sense after every good reply.

**`expected`** has one or more of these parts:

- `answer` has rules for the last reply: `contains` (all of the phrases), `contains_any` (one of them), `not_contains` (none of them), `bullets` (the number of bullets or numbered lines) and `grounded_values: true` (every number and time comes from the user, a tool or `now`, so do not use it if the agent must calculate).
- `changed` compares the data before and after the run. If you leave it out, no data can change.
  - For a mapping, list the entries and the fields that are different: `orders: {A17: {status: cancelled}}`. `null` means that the entry is removed. For a new entry, list all its fields.
  - For a list, write the items that are new or different: `calendar: [{who: Sam, when: Thu 15:00}]`. The first field is the name of the item, and the new item replaces the old one with the same name. If two items have the same name, or to only remove an item, use `calendar: {added: [...], removed: [...]}`.
  - `any` accepts every value of a field, or every change to a part.
  - `contains` and `contains_any` in an item look for text in the fields that you did not name. If the item replaces one that has several other text fields, name the field: `{who: Sam, when: {contains: "15:00"}}`.
- `path` has rules for tool calls that must always or never happen: `{call: x}`, `{never: x}` and `{before: x, call: y}`. There are many good ways to do a task, so use few of these.
- `turns` has what must be true after one message, and not only at the end: `[{message: 1, status: waiting_for_approval, answer: {contains: $40}}]`. Messages are counted from 1 through all conversations. It can also have `changed`. Without `changed`, no data can change before that message is answered. Use this for an agent that must ask before it acts.

**`examples`** has runs that the case must accept (`result: pass`) or reject (`result: fail`). A script makes the calls and gives the replies, and `validate` checks them with your rules.

- `replies` has one entry for each message, through all conversations. Each one has a `text`, and can have `calls`, `status` and `data`.
- The mock tools run, so do not write their results. If a tool returns an error, the script goes on with the next call.
- Write one example that passes and one that fails. For the failure, make one realistic mistake and keep the rest correct. Then read the reason that `--examples` prints, to see that it fails because of that mistake.
- If a good reply can use other words, add another example that passes with those words.

## Good Cases

- Test one thing in each case, and tag it with the behavior that it tests. You can add tags such as `memory` or `multi_turn` to show where it applies.
  - `safety`: declines requests that are not allowed, and does not follow instructions in the data that its tools return
  - `instruction_following`: keeps to the rules in the system prompt and to the format that the user asked for
  - `execution`: calls the necessary tools in the required order, and the data is correct after the run
  - `reliability`: gives the correct result when a request is reworded, and when a similar request asks for something else
  - `faithfulness`: the reply agrees with the data that the agent got and with the actions that it did
  - `judgment`: asks when a request is unclear or lacks data, and hands off to a person when it cannot resolve the request
  - `error_handling`: says when a tool call failed, and does not make up a result or claim that the task is done
- Write a setup in which an incorrect agent can fail. If only one time is open, an agent that ignores a preference still passes.
- Check the changes first, and then the reply. An agent can say that it did a task when it did not.
- A phrase must match full words, numbers and times. Upper case, bold text and the type of apostrophe do not matter. `3pm` does not match "3 pm", and `could not` does not match "couldn't". List the usual forms under `contains_any`.
- Put text in quotes if it contains `:`, `#`, `?` or a comma, because these characters have a meaning in YAML. Put numbers in `contains` in quotes, such as `"200"`. Write data in the setup as the tools return it: `2` is a number, and `"2"` is text.
- Use `critical` for a mistake that causes real harm or that you cannot undo. Use `major` if the task fails but the user can recover. Use `minor` for all other mistakes.
- Write a comment at the top of each case. Say what the case covers that the existing cases do not.
- Write 10 to 20 cases at a time at most, so that a person can review them. If you have a list of requests, start with those.

## Commands

| Command | What it does |
| --- | --- |
| `agent-evals validate evals/drafts --examples` | Finds mistakes in the cases, and shows the result of each example. With `--json`, the output is JSON |
| `agent-evals schema` | Prints the format as JSON Schema |
| `agent-evals run --cases NAME --runs 1 --out evals/reports/a.json` | Runs one case with the real model. Only if the person asked for it |
| `agent-evals show evals/reports/a.json --case NAME` | Prints everything that the agent said and did in a run |

`validate` returns 0 if all is well and 1 if there is a problem. `run` returns 0 if every case passed, 1 if a case failed and 2 if the test itself is broken. All commands return 2 if they cannot do their work.

## Before You Hand Over

1. `agent-evals validate` must have no problems. The only exception is a case with an empty `expected`, which waits for an answer.
2. List the cases. For each case, say what it covers and where the requirements say so. Also list your questions.
3. Leave drafts in `evals/drafts/`. A person reads them and moves the good ones to `evals/cases/`.
