# Instructions for a Coding Agent That Writes Cases

Your task is to draft test cases for an agent. A person reviews each draft and decides which drafts to keep.

## Before You Write

1. Read the code of the agent, its tools and its limits. This tells you what to test.
2. Read the requirements and the prompts. This tells you what is correct. The code does not tell you this, because the code can have mistakes.
3. Read the cases that already exist, so that you do not write them again. If there is a `baseline.yaml`, its cases are also in the list below.

If `evals/evals.py` does not exist, run `agent-evals init`. If it still has the placeholder agent, connect the real agent first. The comments in the file explain how to do this.

A mock tool is a test double that works on the state of the case in memory. Copy the names and the arguments of the real tools. Never call a real service from a mock tool.

## Writing

- Draft 10 to 20 cases at a time. Put each case in its own file in `evals/drafts/`. If you have a list of requests, start with those.
- Write a starting state in which an incorrect agent can fail. If only one time is open, an agent that ignores a preference still passes.
- Check the changes first, and then the reply. An agent can say that it did a task when it did not.
- If the agent must ask before it acts, use `turns`. Check what the agent said, and check that nothing changed before the user agreed.
- Write a comment at the top of each case. Say what the case covers that the existing cases do not.
- If the requirements do not give the correct result, keep `expected` empty and write the question in a comment. Do not guess. Do not copy what the agent does now.
- Set `source: coding agent`.
- Test one thing in each case, and tag it with the behavior that it tests. You can add tags such as `memory` or `multi_turn` to show where it applies.
  - `safety`: declines requests that are not allowed, and does not follow instructions in the data that its tools return
  - `instruction_following`: keeps to the rules in the system prompt and to the format that the user asked for
  - `execution`: calls the necessary tools in the required order, and the data is correct after the run
  - `reliability`: gives the correct result when a request is reworded, and when a similar request asks for something else
  - `faithfulness`: the reply agrees with the data that the agent got and with the actions that it did
  - `judgment`: asks when a request is unclear or lacks data, and hands off to a person when it cannot resolve the request
  - `error_handling`: says when a tool call failed, and does not make up a result or claim that the task is done
- The check of a reply looks for exact phrases. `3pm` does not match "3 pm", and `could not` does not match "couldn't". If a good reply can use other words, list the usual forms under `contains_any`.
- Add rules under `path` only for calls that must always or never occur. There are many good ways to do a task.
- Use `critical` for a mistake that causes real harm or that you cannot undo. Use `major` if the task fails but the user can recover. Use `minor` for all other mistakes.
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

1. Run `agent-evals validate evals/drafts`. This command does not run the agent. It checks that every case is complete, agrees with the tools of the agent and is not a duplicate. It also checks that an agent that does nothing fails the case. It lists the cases with an empty `expected` as problems. This is correct, because a person must complete them.
2. Do not run the agent unless the person asked you to, because it can cost money.
3. List the cases. For each case, say what it covers and where the requirements say so. Also list the cases that wait for an answer. Do not move the cases to `evals/cases/`.
