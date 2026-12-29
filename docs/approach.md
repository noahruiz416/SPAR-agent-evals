# How I Approach Evals

There are four parts to testing an agent.

First, you have to choose a model or an agent. For this I built [agent-benchmarking](https://github.com/noahruiz416/agent-benchmarking) on top of this package. It runs them on the same general tasks and compares success, cost and tokens.

After this, agent-evals tests if your agent conducts the correct behaviors. Its tools and data are mocked, so the tests can run each time the prompt, the model or the code changes, in this way we isolate away external dependencies purposefully and test how changes to prompts/model type impact agent behavior.

However, a mock cannot show that the real tool works. This needs integration tests, which are not part of this package. They run the agent with its real tools in a test environment, for example with a database that is reset before each run. External APIs can still be mocked, or you can use the test mode of the provider if there is one. Since these tests are slower, they are better suited to a few checks before a release.

Finally, once your agent has users, agent-evals can read their recorded conversations. A mistake in one of them can be turned into a case, so that you notice if it comes back.

Both projects grade the outcome instead of the exact steps, since there is usually more than one good way to finish a task. I believe that evals should use as many cheap and deterministic evaluators as possible, so the grading is done with code. Because of this, grading is free and the same trace always gets the same grade. A model should only be used as a judge for what code cannot check, such as the tone of a reply.
