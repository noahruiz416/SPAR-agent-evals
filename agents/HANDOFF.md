# Handoff

The current state of this repository, for the next person or agent. AGENTS.md explains when to read and update it.

**Updated:** 2026-12-28

## State

All six steps of the build order are finished. The owner approved the design of steps 1 and 2 on 2026-12-28, and chose a pass rate of 80% for major cases with 5 runs per case. No agent with a real model has been connected yet, so this is the most useful thing to try next.

## In progress

| Task | Branch | Who | Where it stands |
| --- | --- | --- | --- |
| None | | | |

## Next

1. Connect an agent with a real model, and read every failure. The phrases that the baseline looks for are the part that is most likely to need work. This costs money, so ask the owner first.
2. Look at the questions below, and at question 3 and 4 in particular, before people write many cases.
3. The list for later has an OpenTelemetry trace source, the judge kit, a review flow for drafts with a coverage view, simulated users and adapters for specific frameworks. None of them are started.

## Questions for the owner

None of these block anyone from using the kit.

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

9. `Run` has a `seconds` field, because `compare` needs the time and an agent may not record any steps.
10. A trace has no starting data, so a draft made from one replays what the tools returned. A fake tool that changes data is always used instead of the replay, since the change has to happen. If the agent makes a call that the trace does not have and there is no fake version, the run is an error.
11. A run with a cost limit stops at the first run whose cost is unknown, and keeps what it has.
12. A suite that is changed after `fixed()` loses its version.

## Good to know

- Cases that should not be tuned against can go in a folder or under a tag of their own. The kit does not treat them in a special way.
- The baseline finds refusals and admitted failures by phrases such as "could not", so an agent can fail for its wording. `says` replaces the phrases. With a real model, read these failures first.
- The baseline only notices an injected instruction if following it changes something, uses a forbidden tool or removes the answer.
- YAML normally reads `14:00` as 840 and `no` as false. The loader in `core/cases.py` keeps them as text.
- The first problem in a report is the one with the earliest step, which is where the change happened. The reason behind it can be earlier. In the calendar example it is a memory search that never took place.

## Log

**2026-12-28, Codex, `docs/branch-workflow`.** Documented fork contributions, review and cleanup after merge. Checked documentation links and staged files.

**2026-12-28, Codex, `codex/refactor`.** Live runs and recorded traces now produce results through the same scoring function. All 219 tests passed.

**2026-12-28, Codex, `codex/organize-docs`.** Moved the contributor guide and security policy into `.github/` to keep the root clear. Checked links and staged files.

**2026-12-28, Codex, `codex/agent-map`.** Grouped the handoff, writing guide and coding map in `agents/` so each task can start with the relevant files. Checked local links and staged files.

**2026-12-28, Codex, `codex/open-source-readiness`.** Added file checks, credential scanning and a contributor guide to keep real traces, reports and draft cases out of Git. All 219 tests passed locally, along with file checks, workflow lint and a simulated credential test. No paid model ran.

**2026-12-28, Claude Code, `claude/lucid-bohr-hkyz7b`.** Built steps 5 and 6: the command line, saved reports, compare, a cost limit, parallel runs, traces from files with redaction, drafts, `validate` and the instructions for coding agents. All 219 tests passed locally on Python 3.10 and 3.13.

**2026-12-28, Claude Code, `claude/lucid-bohr-hkyz7b`.** Built step 4: 11 baseline templates that are filled in from one file, suites that remember what was skipped, and a report that decides if a release is blocked. The calendar agent got six more bugs, so that every template has one that makes it fail. All 164 tests passed locally on Python 3.10 and 3.13.

**2026-12-28, Claude Code, `claude/lucid-bohr-hkyz7b`.** Built step 3, a support agent that runs in an async loop around a scripted model and does not import the kit. Its adapter worked without changes to the core. Using it led to three clearer messages: a part that is missing in the setup, a change inside a mapping, and a made up value that appears twice. All 121 tests passed locally on Python 3.10 and 3.13, and 200 runs of each case gave the same result.

**2026-12-28, Claude Code, `claude/lucid-bohr-hkyz7b`.** Built steps 1 and 2: the run record, environment, runner, checks, case files and a short text report, with a sample calendar agent that has four bugs. All 108 tests passed locally on Python 3.10 and 3.13. We also broke 19 parts of the kit on purpose to see if the tests notice, and added tests for the 3 that they missed.
