# Handoff

The current state of this repository, for the next person or agent. AGENTS.md explains when to read and update it.

**Updated:** 2026-12-28

## State

Steps 1 and 2 of the build order are finished and wait for a review of the design. No real agent has been connected yet, only the sample agent that follows rules.

## In progress

| Task | Branch | Who | Where it stands |
| --- | --- | --- | --- |
| Steps 1 and 2 | `claude/lucid-bohr-hkyz7b` | Claude Code | Built and tested, waiting for the design review |

## Next

Do not start step 3 before the design is reviewed.

1. Environment and runner around the run record, with the first checks. Done.
2. The sample agent and the calendar example. Done.
3. A second agent that is built differently. If the core needs a special case for it, fix the design before going further.
4. Baseline templates for the seven dimensions, and the severity report with the release rule.
5. Command line, saved reports and compare. After this, `agent-benchmarking` can move onto the kit.
6. File trace source, redaction, turning a failed trace into a case, `validate` and the instruction file for coding agents.

## Questions for the design review

1. `Turn` has three fields that the draft of the run record did not have: `error`, `status` and `data`. Without them, a crash, a reply that waits for approval and structured output would be lost. This is hard to change once results are saved.
2. In `changed`, an item replaces the starting item that has the same first field. This makes the calendar example work as written, but it is a rule that people need to know. The other option is to always list what was added and removed.
3. Fields that a case does not mention count as changes too, such as a `cc` on a message. This is strict, and will need `any` in some cases.
4. `no_made_up_values` is switched on per case, because it would fail an agent that does correct arithmetic.
5. A crash inside `send()` counts as a failure of the agent, while a crash in `start()` or `close()` counts as an error. An adapter can raise `KitError` in `send()` if the problem is not the fault of the agent, such as a provider that is down.
6. The defaults are 5 runs for every severity and 300 seconds per run. How many runs each severity should get is still open.
7. The core depends on PyYAML, because cases are written in YAML.
8. The name to publish under. `pip index versions agent-evals` found nothing on PyPI on 2026-12-28, though this does not show if the name is reserved.

## Good to know

- YAML normally reads `14:00` as 840 and `no` as false. The loader in `core/cases.py` keeps them as text.
- The first problem in a report is the one with the earliest step, which is where the change happened. The reason behind it can be earlier. In the calendar example it is a memory search that never took place.
- Runs happen one after another and are not saved to disk by the kit yet, although `Run.to_json()` works. Both belong to step 5.

## Log

**2026-12-28, Claude Code, `claude/lucid-bohr-hkyz7b`.** Built steps 1 and 2: the run record, environment, runner, checks, case files and a short text report, with a sample calendar agent that has four bugs. All 108 tests passed locally on Python 3.10 and 3.13. We also broke 19 parts of the kit on purpose to see if the tests notice, and added tests for the 3 that they missed.
