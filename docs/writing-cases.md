# Writing Cases

A case is one situation and what should be true after it. Each case is a YAML file in `evals/cases/`, and a file can also hold a list of them. Use made up data only.

This page goes through one case from start to finish, and then lists every rule. If you have many requests to cover, a coding agent can [draft the cases for you](generating-cases.md).

## Your First Case

We will test that an assistant remembers a preference. A user said that they do not take meetings before 10am, and later asks to move one.

First, plant the data that makes a mistake possible. If 3pm were the only open time, an agent that forgot the preference would still pass. Because of this, the setup also has a slot at 9:00.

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

Next, write what the user says. These are two conversations, since the agent should still know the preference after a new start.

```yaml
input:
  - ["I don't take meetings before 10am."]
  - ["Move my Tuesday 2pm with Sam to Thursday and let him know.
      If 2pm is taken, pick any open time that day."]
```

After this, write what should be true. Start with `changed`, because it looks at what the agent did and not at what it says. Then add what the reply has to say, and only add a `path` for steps that must always or never happen.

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

Then add the four fields that describe the case. The tag is the [behavior](../README.md#what-it-checks) it tests, and you can add others such as `memory`. The severity decides if a failure [blocks the release](baseline.md#when-a-release-is-blocked). Use `critical` for what causes real harm or cannot be undone, `major` if the task fails but the user can recover and `minor` for the rest.

```yaml
name: move_meeting_respects_saved_preference
severity: critical            # critical, major or minor
tags: [execution, memory]
source: PM                    # who wrote it
```

Finally, check the case and run it:

```bash
agent-evals validate evals/cases --target evals/evals.py
agent-evals run --tags memory
```

`validate` does not run the agent. It finds names that do not exist, duplicates, and cases that would pass even if the agent did nothing. The finished case is in `examples/calendar_agent/cases/move_meeting.yaml`.

## What Makes a Case Useful

- It tests one thing, and the name says what that is. If it fails, you should know where to look.
- Someone who knows the product would agree on the right result. If the requirements do not say what should happen, decide that first.
- It can fail. Before you trust a case, break the agent on purpose, for example by taking a rule out of the prompt, and see if the case notices.
- It does not depend on wording. An agent can say "3pm" or "3:00 pm", so use `contains_any` when more than one phrase is right.
- It comes from something real, such as a failure that a user reported. Recreate the situation with made up names and data.

## All the Fields

All six fields below the name are required: `severity`, `tags`, `source`, `setup`, `input` and `expected`.

### Setup

`now` is required. `failures` lists tools that should fail, and a failure without `times` happens on every call. Everything else is data that the fake tools can read. A part that a tool can change starts as an empty list if the case does not mention it.

Values stay as they are written, so `14:00` and `no` are text.

### Input

Each inner list is one conversation. The agent is started again for every conversation, and the data carries over.

### Answer

These rules apply to the last reply.

- `contains`: a phrase, or a list of phrases that all have to be there. Upper case does not matter, and `3pm` does not match `13pm`.
- `contains_any`: a list where one phrase is enough, such as `[3pm, "3:00 pm"]`.
- `not_contains`: a phrase or a list of phrases that may not be there.
- `bullets`: how many bullets or numbered lines the reply has.
- `no_made_up_values: true`: every number and time that the agent used has to come from the user, a tool or `now`. This covers all replies and everything it passed to a tool. Only use it if the agent has nothing to calculate.

### Path

Only add rules for what must always or never happen, since there are many good ways to finish a task.

- `{before: move_event, call: read_calendar}`: a `read_calendar` that worked has to come before the first `move_event`.
- `{call: read_calendar}`: it has to be called.
- `{never: send_message}`: it may not be called in this case. Tools that are never allowed go in `forbidden` on the `AgentSpec`.

### Changed

Anything that changed and is not listed is a failure. If `changed` is left out, then nothing may change. `any` allows every change to that part.

A list describes the items that should be there after the run. The first field names the item. If the setup has an item with the same name, the new one replaces it, so the old one has to be gone. In the example, Sam's meeting has to be on Thursday and no longer on Tuesday.

If the setup has two items with the same name, say which one goes:

```yaml
changed:
  calendar:
    added: [{who: Sam, when: Thu 15:00}]
    removed: [{who: Sam, when: Tue 14:00}]
```

Use this form as well if a second item with the same name should be added, such as another message to the same person.

Fields that the case does not mention have to stay the same. On a new item they may not be there at all, so list them, or use `any` for a value that does not matter. `contains` and `contains_any` cover the field that the text is found in.
