"""Connects the support agent to agent-evals. Run the cases from the root of the project with `agent-evals run`."""

import hashlib
from pathlib import Path

from agent_evals import AgentSpec, load_cases
from bookshop.agent import PROMPT, Chat
from bookshop.models import load_model, model_name

from mock_tools import TOOLS


def support_agent(prompt: str = PROMPT, name: str = "") -> AgentSpec:
    """The real agent and model, with mock tools. The arguments let you try another prompt or model."""
    name = name or model_name()
    model = load_model(name)

    def start(env):
        chat = Chat(model, list(env.tools.values()), env.now, prompt)

        def ask(message):
            before = len(chat.messages) + 1
            reply = chat.ask(message)
            for usage in (m.usage_metadata for m in chat.messages[before:] if m.type == "ai" and m.usage_metadata):
                env.model_call("support", name, tokens_in=usage["input_tokens"], tokens_out=usage["output_tokens"])
            return reply

        return ask

    # `compare` lists what is different between two reports, so it is worth saying which prompt this was
    versions = {"model": name, "prompt": hashlib.sha256(prompt.encode()).hexdigest()[:8]}
    return AgentSpec(start=start, tools=TOOLS, max_steps=12, versions=versions)


agent = support_agent()
suite = load_cases(Path(__file__).parent / "cases")
