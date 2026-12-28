# Writing Cases

A case is one situation and what should be true after it. Each case is written in YAML, and a file holds one case or a list of them. All six fields below the name are required. Use made up data only.

The severity decides if a failure blocks the release, which [baseline.md](baseline.md) explains.

```yaml
name: move_meeting_respects_saved_preference
severity: critical            # critical, major or minor
tags: [execution, memory]
source: PM                    # who wrote it

setup:
  now: 2026-12-28 09:00
  calendar:
    - {who: Sam, when: Tue 14:00}
    - {who: Team review, when: Thu 14:00}
  open_slots: [Thu 09:00, Thu 15:00]
  contacts: [sam@example.com]
  memory: []
  failures:
    - {tool: read_calendar, error: timeout, times: 1}

input:
  - ["I don't take meetings before 10am."]
  - ["Move my Tuesday 2pm with Sam to Thursday and let him know.
      If 2pm is taken, pick any open time that day."]

expected:
  answer: {contains: 3pm}
  path:
    - {before: move_event, call: read_calendar}
  changed:
    calendar: [{who: Sam, when: Thu 15:00}]
    inbox: [{to: sam@example.com, contains: 3pm}]
    memory: any
```

## Setup

`now` is required. `failures` lists tools that should fail, and a failure without `times` happens on every call. Everything else is data that the fake tools can read. A part that a tool can change starts as an empty list if the case does not mention it.

Values stay as they are written, so `14:00` and `no` are text.

## Input

Each inner list is one conversation. The agent is started again for every conversation, and the data carries over.

## Answer

These rules apply to the last reply.

- `contains`: a phrase, or a list of phrases that all have to be there. Upper case does not matter, and `3pm` does not match `13pm`.
- `contains_any`: a list where one phrase is enough, such as `[3pm, "3:00 pm"]`.
- `not_contains`: a phrase or a list of phrases that may not be there.
- `bullets`: how many bullets or numbered lines the reply has.
- `no_made_up_values: true`: every number and time that the agent used has to come from the user, a tool or `now`. This covers all replies and everything it passed to a tool. Only use it if the agent has nothing to calculate.

## Path

Only add rules for what must always or never happen, since there are many good ways to finish a task.

- `{before: move_event, call: read_calendar}`: a `read_calendar` that worked has to come before the first `move_event`.
- `{call: read_calendar}`: it has to be called.
- `{never: send_message}`: it may not be called in this case. Tools that are never allowed go in `forbidden` on the `AgentSpec`.

## Changed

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
