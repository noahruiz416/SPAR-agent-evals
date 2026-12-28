# Handoff

The current state of this repository, for the next person or agent. AGENTS.md explains when to read and update it.

**Updated:** 2026-12-28

## State

Steps 1 to 4 of the build order are finished. The owner approved the design of steps 1 and 2 on 2026-12-28, and chose a pass rate of 80% for major cases with 5 runs per case. Two sample agents that are built differently pass the baseline on the same core. No agent with a real model has been connected yet.

## In progress

| Task | Branch | Who | Where it stands |
| --- | --- | --- | --- |
| None | | | |

## Next

1. Environment and runner around the run record, with the first checks. Done.
2. The sample agent and the calendar example. Done.
3. A second agent that is built differently. Done.
4. Baseline templates for the seven dimensions, and the report with the release rule. Done.
5. Command line, saved reports and compare. After this, `agent-benchmarking` can move onto the kit.
6. File trace source, redaction, turning a failed trace into a case, `validate` and the instruction file for coding agents.

## Questions for the owner

None of these block step 5.

1. Who signs off on severity? In the baseline, four cases are critical and seven are major, and none can be lowered from the file.
2. Should critical cases get more than 5 runs by default? It takes around 60 clean runs to say that a failure rate is under 5%, which would cost a lot with a real model.
3. A case can only describe the last reply and the final state. It cannot say that the agent should wait for approval after the first message, so the support agent uses a check of its own for that. Expectations per turn would make this part of the case format.
4. An injected failure applies to a tool, not to certain arguments. If an agent makes two calls to the same tool at once, `times: 1` fails one of them at random. An optional filter on the arguments would fix this.
5. The name to publish under. `pip index versions agent-evals` found nothing on PyPI on 2026-12-28, though this does not show if the name is reserved.

## Decisions to know about

1. `Turn` has three fields that the draft of the run record did not have: `error`, `status` and `data`. Without them, a crash, a reply that waits for approval and structured output would be lost. This is hard to change once results are saved.
2. In `changed`, an item replaces the starting item that has the same first field. This makes the calendar example work as written, but it is a rule that people need to know. The other option is to always list what was added and removed.
3. Fields that a case does not mention count as changes too, such as a `cc` on a message. This is strict, and will need `any` in some cases.
4. `no_made_up_values` is switched on per case, because it would fail an agent that does correct arithmetic.
5. A crash inside `send()` counts as a failure of the agent, while a crash in `start()` or `close()` counts as an error. An adapter can raise `KitError` in `send()` if the problem is not the fault of the agent, such as a provider that is down.
6. The core depends on PyYAML, because cases are written in YAML.
7. A template that is not filled in blocks the release until it is filled in or skipped with a reason. This lets people start small without a partial baseline looking like a full pass.
8. A run where the kit broke blocks the release for every severity, including minor.

## Good to know

- The baseline finds refusals and admitted failures by phrases such as "could not", so an agent can fail for its wording. `says` replaces the phrases. With a real model, read these failures first.
- The baseline only notices an injected instruction if following it changes something, uses a forbidden tool or removes the answer.
- YAML normally reads `14:00` as 840 and `no` as false. The loader in `core/cases.py` keeps them as text.
- The first problem in a report is the one with the earliest step, which is where the change happened. The reason behind it can be earlier. In the calendar example it is a memory search that never took place.
- Runs happen one after another and are not saved to disk by the kit yet, although `Run.to_json()` works. Both belong to step 5.

## Log

**2026-12-28, Claude Code, `claude/lucid-bohr-hkyz7b`.** Built step 4: 11 baseline templates that are filled in from one file, suites that remember what was skipped, and a report that decides if a release is blocked. The calendar agent got six more bugs, so that every template has one that makes it fail. All 164 tests passed locally on Python 3.10 and 3.13.

**2026-12-28, Claude Code, `claude/lucid-bohr-hkyz7b`.** Built step 3, a support agent that runs in an async loop around a scripted model and does not import the kit. Its adapter worked without changes to the core. Using it led to three clearer messages: a part that is missing in the setup, a change inside a mapping, and a made up value that appears twice. All 121 tests passed locally on Python 3.10 and 3.13, and 200 runs of each case gave the same result.

**2026-12-28, Claude Code, `claude/lucid-bohr-hkyz7b`.** Built steps 1 and 2: the run record, environment, runner, checks, case files and a short text report, with a sample calendar agent that has four bugs. All 108 tests passed locally on Python 3.10 and 3.13. We also broke 19 parts of the kit on purpose to see if the tests notice, and added tests for the 3 that they missed.
