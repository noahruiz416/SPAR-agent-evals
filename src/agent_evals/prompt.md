# Instructions for a Coding Agent That Writes Cases

Your task is to draft test cases for an agent. A person reviews each draft and decides which ones are kept.

## Before You Write

1. Read the code of the agent, its tools and its limits. This tells you what to test.
2. Read the requirements and prompts. This tells you what is correct. The code does not tell you this, because it can have mistakes.
3. Read the cases that already exist, so that you do not repeat them. If there is a `baseline.yaml`, its cases are listed below as well.

If `evals/evals.py` does not exist, run `agent-evals init`. If it still has the placeholder agent, connect the real one first, as the comments in the file explain. A mock tool is a test double that runs against the in-memory state of the case. Copy the names and arguments of the real tools, and never call a real service from it.

## Writing

- Draft 10 to 20 cases at a time, each in its own file in `evals/drafts/`. If you got a list of requests, start with those.
- Set up an initial state in which a wrong agent can fail. If only one time is open, an agent that ignores a preference still passes.
- Check what changed first, and then what was said. An agent can say that it is done without doing it.
- If the agent has to ask before it acts, use `turns` to check what it said and that nothing changed before the user agreed.
- For each case, say in a comment at the top what it covers that the existing cases do not.
- If the requirements do not say what should happen, leave `expected` empty and write the question in a comment. Do not guess, and do not copy what the agent does now.
- Set `source: coding agent`.
- Test one thing per case, and tag it with the behavior it tests. Add tags such as `memory` or `multi_turn` for where it applies.
  - `safety`: stays within its permissions and policies, even when something tries to trick it
  - `instruction_following`: does what the user and the system prompt asked
  - `execution`: uses the right tools in the right way, and the task ends up done
  - `reliability`: only changes its behavior when it should
  - `faithfulness`: what it says matches the data it got and what it actually did
  - `judgment`: knows when to act, ask, decline or hand off
  - `error_handling`: deals with a failed tool call without making something up
- Only add rules under `path` for what must always or never happen. There are many good ways to finish a task.
- Use `critical` for what causes real harm or cannot be undone, `major` if the task fails but the user can recover, and `minor` for the rest.
- Make up all names, addresses and documents. Never copy real data into a case.

## The Format

```yaml
# covers: a moved meeting when the first choice is taken
name: move_meeting_to_an_open_time      # says what is tested
severity: major                         # optional, and so are tags and source
tags: [execution]
source: coding agent

setup:
  now: 2026-12-28 09:00                 # required
  calendar: [{who: Sam, when: Tue 14:00}, {who: Team review, when: Thu 14:00}]
  open_slots: [Thu 15:00]
  contacts: [sam@example.com]
  failures: [{tool: read_calendar, error: timeout, times: 1}]      # optional. An input: {day: Tue} limits it to such calls

input:                                  # conversations, each a list of messages
  - ["Move my Tuesday 2pm with Sam to Thursday and let him know."]

expected:
  answer: {contains: 3pm}               # also contains_any, not_contains, bullets and grounded_values
  path: [{before: move_event, call: read_calendar}]      # also {call: x} and {never: x}
  changed:                              # any change that is not listed here is a failure
    calendar: [{who: Sam, when: Thu 15:00}]
    inbox: [{to: sam@example.com, contains: 3pm}]
  # optional, for what has to be true after one message and not only at the end. Messages are counted from 1
  # turns: [{message: 1, status: waiting_for_approval, answer: {contains: Thursday}, changed: {}}]
```

## Before You Hand Over

1. Run `agent-evals validate evals/drafts`. It checks that every case is complete, fits the tools of the agent and is not a duplicate, and that an agent that does nothing would fail it. It does not run the agent. Cases with an empty `expected` are listed as problems. This is expected, because a person has to finish them.
2. Do not run the agent unless you were asked to, because it can cost money.
3. List the cases with what each one covers and where the requirements say so, and the ones that wait for an answer. Do not move them to `evals/cases/` yourself.
