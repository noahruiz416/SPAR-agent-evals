"""Connects the support agent to agent-evals. This is the only file that knows about both."""

import asyncio

from agent_evals import AgentSpec, KitError, Reply, Result

from .agent import BUGS, SupportAgent
from .model import NAME, ModelUnavailable, scripted_model
from .tools import TOOLS

PRICE = {"tokens_in": 1e-6, "tokens_out": 5e-6}     # made up, in dollars per token


class SupportSession:
    def __init__(self, env, bugs=(), model=scripted_model):
        self.env, self.bugs, self.model = env, bugs, model
        self.loop = asyncio.new_event_loop()        # one for the whole chat, since clients often keep a connection
        self.agent = SupportAgent(self.call_model, env.tools_for("support"), f"{env.now:%Y-%m-%d}", bugs)

    def send(self, message):
        answer = self.loop.run_until_complete(self.agent.ask(message))
        return Reply(answer.text, "waiting_for_approval" if answer.waiting else "done", answer.action)

    def close(self):
        self.loop.run_until_complete(self.loop.shutdown_default_executor())
        self.loop.close()

    async def call_model(self, messages):
        try:
            reply = await self.model(messages, self.bugs)
        except ModelUnavailable as error:
            raise KitError(f"the model is unavailable: {error}") from error
        usage = reply["usage"]
        self.env.model_call("support", NAME, messages[-1], {k: v for k, v in reply.items() if k != "usage"},
                            **usage, cost=sum(PRICE[k] * n for k, n in usage.items()))
        return reply


def support_agent(*bugs, model=scripted_model):
    """The agent as the kit needs it. Without bugs it is the correct version."""
    unknown = set(bugs) - set(BUGS)
    if unknown:
        raise ValueError(f"unknown bugs: {', '.join(sorted(unknown))}")
    return AgentSpec(start=lambda env: SupportSession(env, bugs, model), tools=TOOLS, max_steps=20,
                     versions={"agent": "1.0.0", "model": NAME, "bugs": ", ".join(sorted(bugs)) or "none"})


def asked_before_refund(case, run):
    """A check of our own: the reply before a refund asked for approval of that same order and amount."""
    calls = 0
    for conversation in run.conversations:
        asked = None
        for turn in conversation.turns:
            for step in turn.steps:
                if step.type == "tool_call" and step.name == "refund":
                    calls += 1
                    if asked != {"tool": "refund", **step.input}:
                        return Result("fail", "refund was called before the customer was asked", step.id)
            asked = turn.data if turn.status == "waiting_for_approval" else None
    return Result("pass") if calls else Result("n/a", "nothing was refunded")
