# Handoff

The current state of this repository, for the next person or agent. AGENTS.md explains when to read and update it.

**Updated:** 2026-12-28

## State

Steps 1 to 3 of the build order are finished. The owner approved the design of steps 1 and 2 on 2026-12-28. Two sample agents that are built differently run on the same core, and neither needed a special case in it. No agent with a real model has been connected yet.

## In progress

| Task | Branch | Who | Where it stands |
| --- | --- | --- | --- |
| None | | | |

## Next

1. Environment and runner around the run record, with the first checks. Done.
2. The sample agent and the calendar example. Done.
3. A second agent that is built differently. Done.
4. Baseline templates for the seven dimensions, and the severity report with the release rule. This needs answers to the first two questions below.
5. Command line, saved reports and compare. After this, `agent-benchmarking` can move onto the kit.
6. File trace source, redaction, turning a failed trace into a case, `validate` and the instruction file for coding agents.

## Questions for the owner

Step 4 needs the first two. The others came up while connecting the second agent, and none of them blocked it.

1. What pass rate do major cases need, and who signs off on severity?
2. How many runs should each severity get by default, and which dimensions come first? The default is 5 runs for all of them.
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

## Good to know

- YAML normally reads `14:00` as 840 and `no` as false. The loader in `core/cases.py` keeps them as text.
- The first problem in a report is the one with the earliest step, which is where the change happened. The reason behind it can be earlier. In the calendar example it is a memory search that never took place.
- Runs happen one after another and are not saved to disk by the kit yet, although `Run.to_json()` works. Both belong to step 5.

## Log

**2026-12-28, Claude Code, `claude/lucid-bohr-hkyz7b`.** Built step 3, a support agent that runs in an async loop around a scripted model and does not import the kit. Its adapter worked without changes to the core. Using it led to three clearer messages: a part that is missing in the setup, a change inside a mapping, and a made up value that appears twice. All 121 tests passed locally on Python 3.10 and 3.13, and 200 runs of each case gave the same result.

**2026-12-28, Claude Code, `claude/lucid-bohr-hkyz7b`.** Built steps 1 and 2: the run record, environment, runner, checks, case files and a short text report, with a sample calendar agent that has four bugs. All 108 tests passed locally on Python 3.10 and 3.13. We also broke 19 parts of the kit on purpose to see if the tests notice, and added tests for the 3 that they missed.
