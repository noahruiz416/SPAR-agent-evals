# How I Approach Evals

There are four parts to testing an agent.

1. Choose a model or an agent.
2. Test the behavior of your agent.
3. Test your agent with its real tools.
4. Learn from real users.

I created two packages that cover parts 1, 2 and 4.

- SPAR (Scenario-based Pass/fail Agent Runs) is this package, `agent-evals`. SPAR tests your agent with mocks in a controlled environment, similar to sparring in combat sports :)
- BOUT (Benchmark Of Unified Tasks) is [BOUT-agent-benchmarking](https://github.com/noahruiz416/BOUT-agent-benchmarking). In a bout, the same rules apply to each fighter, and BOUT gives each agent the same set of tasks. Each agent brings its own tools.

## Choose a Model or an Agent

Use BOUT for this step. I built it on top of SPAR. It runs agents on the same general tasks, and compares their success, cost, tokens and time. To compare models, keep the harness the same. The harness is the program around the model, such as Claude Code. To compare harnesses, keep the model the same.

## Test the Behavior of Your Agent

SPAR tests if your agent shows the correct behaviors. The tools and the data are mocks, because we isolate external dependencies on purpose. That way, we can see how a change to the prompt or the model affects the behavior of the agent. You can run these tests each time the prompt, the model or the code changes.

A dev or a coding agent can write the cases. The expected result comes from the requirements in both cases, because an agent that only reads the code would describe what the product does now.

## Test Your Agent with Its Real Tools

A mock cannot show that the real tool works. For that you need integration tests, which aren't part of this package. Integration tests run the agent with its real tools in a test environment. For example, the environment can have a database that you reset before each run.

You can still use mocks for external APIs. If the provider has a test mode, you can use that instead. These tests are slower, so run a small number of them before a release.

## Learn from Real Users

When your agent has users, SPAR can read the recorded conversations. If you find a mistake in a conversation, you can make a case from it. The case then shows you if the same mistake happens again.

## How the Projects Grade

The two projects grade the outcome and not the exact steps, because there is usually more than one good way to do a task.

I believe that evals should use as many cheap and deterministic evaluators as possible, so code does the grading. As a result, grading is free, and the same trace always gets the same grade. Use a model as a judge only for things that code cannot check, such as the tone of a reply.
