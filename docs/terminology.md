# Terminology

These terms mean the same in the code, the docs and the error messages.

| Term | Meaning in this kit |
| --- | --- |
| Case | One scenario: the initial state, the user messages and the assertions about the outcome |
| Run | One trial of a case. Each case has several, because a model is not deterministic |
| Mock tool | A test double with the interface of a real tool, which reads and changes the state of the case |
| State | The data that the mock tools work on. The kit compares it before and after a run |
| Trajectory | The ordered steps of a run: tool calls, model calls and handoffs. `path` has the assertions about its tool calls |
| Grounded value | A number or time in a reply or a tool argument that also appears in what the user, a tool or the clock of the case gave the agent |
| Failure and error | A failure is wrong behavior of the agent. An error is a problem in the test itself, and says nothing about the agent |
| Release gate | The rule that turns the results into a decision: critical cases pass every run, and major ones a set share |
| `pass^k` | The probability that all k runs of a case pass. `compare` estimates it by the share of cases where they did |
| 95% CI | A bootstrap confidence interval of the success rate, which resamples whole cases. The [design notes](design.md#statistics) have the details |
