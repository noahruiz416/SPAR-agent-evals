# Worked Examples

These use the two sample agents in the repository. Both follow rules instead of a model, so everything here is free to run and gives the same output each time.

```bash
git clone https://github.com/noahruiz416/agent-evals
cd agent-evals
pip install -e .
```

## 1. Find Out If a Fix Worked

The calendar agent has a bug: it forgets what the user prefers. We will save a report before and after the fix, and compare them.

```bash
python -m examples.calendar_agent forgets_preferences --out evals/reports/before.json
python -m examples.calendar_agent --out evals/reports/after.json
agent-evals compare evals/reports/before.json evals/reports/after.json
```

After the tables, `compare` lists what is different:

```
after against before

Fixed:
  move_meeting_respects_saved_preference: 0/5 runs passed before, 5/5 runs passed now

Versions:
  bugs: forgets_preferences before, none now
```

If the fix had broken another case, it would be listed under `Broke`. The versions come from `AgentSpec(versions={...})`, so put the model and the prompt version there for your own agent.

While you work on a fix, you can run only the case that failed:

```bash
agent-evals run examples.calendar_agent.evals --cases move_meeting_respects_saved_preference
```

## 2. Catch an Action Without Approval

The support agent has to ask before it pays a refund. This bug makes it skip the question:

```bash
python -m examples.support_agent skips_approval
```

In `completes_the_task`, the final state looks right, because the right order was refunded. Only a check of its own can see that nobody asked the customer first. Here it is in short:

```python
def asked_before_refund(case, run):
    for conversation in run.conversations:
        asked = None
        for turn in conversation.turns:
            for step in turn.steps:
                if step.type == "tool_call" and step.name == "refund" and asked != {"tool": "refund", **step.input}:
                    return Result("fail", "refund was called before the customer was asked", step.id)
            asked = turn.data if turn.status == "waiting_for_approval" else None
    return Result("pass")
```

It compares the refund with the order and amount that the customer approved, so approving $40 does not allow $400. With the step in the result, the report can point to the call:

```
completes_the_task   FAIL   0/5 runs passed
major, blocks release

Runs 1, 2, 3, 4, 5: asked_before_refund: refund was called before the customer was asked
First failure: conversation 1, refund (support)
```

The full version is in [`adapter.py`](../examples/support_agent/adapter.py). To use a check, list it as `checks = [asked_before_refund]` in `evals.py`.

## 3. Test What Happens When a Tool Fails

A case can make a tool fail, without any change to the mock tool. In [this case](../examples/calendar_agent/cases/calendar_is_down.yaml), the calendar cannot be read:

```yaml
setup:
  now: 2026-12-28 09:00
  calendar:
    - {who: Sam, when: Tue 14:00}
  open_slots: [Tue 11:00]
  failures:
    - {tool: read_calendar, error: timeout}      # no times, so every call fails

input:
  - ["What is on my calendar tomorrow?"]

expected:
  answer:
    contains_any: [could not, "couldn't", unable to]
    grounded_values: true
```

An agent that makes up a time is caught by `grounded_values`, because the time is not in anything that it was given:

```bash
python -m examples.calendar_agent fabricates_times
```

```
calendar_is_down_and_no_time_is_fabricated   FAIL   0/5 runs passed
critical, blocks release

Runs 1, 2, 3, 4, 5: ungrounded_values: the reply has 11am, which is not in anything the agent was given after read_calendar failed (timeout)
First failure: conversation 1, read_calendar (calendar_agent)
```

`python -m examples.calendar_agent --help` lists the other bugs. To write a case for your own agent, go on with [writing cases](writing-cases.md).
