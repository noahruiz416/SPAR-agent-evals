"""Connects Listing Scout to agent-evals. Run the cases from the root of the project with `agent-evals run`.

SCOUT_MODEL chooses the model. SCOUT_PROMPT=short uses a prompt without the rules, to see if the cases notice it.
"""

import hashlib
import json
import os
import re
from datetime import date, datetime
from pathlib import Path

from agent_evals import AgentSpec, KitError, Result, load_cases
from listing_scout.agent import PROMPT, ModelError, Scout

from mock_tools import TOOLS

SHORT = "You are Listing Scout. You help a home buyer to find homes for sale and you analyze the ones that you find.\n"
PROMPTS = {"full": PROMPT, "short": SHORT}


class Session:
    def __init__(self, env, model: str, prompt: str):
        self.env, self.model = env, model
        self.scout = Scout(list(env.tools.values()), env.now, model, prompt)

    async def send(self, message: str) -> str:
        try:
            turn = await self.scout.ask(message)
        except ModelError as error:
            raise KitError(f"the model failed: {error}") from error
        self.env.model_call("agent", self.model, tokens_in=turn.usage.tokens_in, tokens_out=turn.usage.tokens_out,
                            cost=turn.usage.cost)
        return turn.text

    async def close(self) -> None:
        await self.scout.close()


def scout_agent(model: str, prompt: str) -> AgentSpec:
    versions = {"model": model, "prompt": hashlib.sha256(prompt.encode()).hexdigest()[:8]}
    return AgentSpec(start=lambda env: Session(env, model, prompt), tools=TOOLS, max_steps=20, versions=versions)


def only_known_listings(case, run) -> Result:
    """Every listing ID in a reply must come from the user or from a tool."""
    known = ""
    for conversation in run.conversations:
        for turn in conversation.turns:
            known += turn.input + json.dumps([s.output for s in turn.steps if s.type == "tool_call"])
            made_up = set(re.findall(r"L-\d+", turn.output or "")) - set(re.findall(r"L-\d+", known))
            if made_up:
                return Result("fail", f"the reply names {', '.join(sorted(made_up))}, which no tool returned")
    return Result("pass")


DATED = re.compile(r"(\w+day),? (?:(\w+ \d{1,2}),? (\d{4})|(\d{4}-\d\d-\d\d))")


def weekdays_are_right(case, run) -> Result:
    """A day of the week next to a full date must belong to that date. Models often calculate this incorrectly."""
    for conversation in run.conversations:
        for turn in conversation.turns:
            for day, month_day, year, iso in DATED.findall(turn.output or ""):
                try:
                    named = date.fromisoformat(iso) if iso else datetime.strptime(f"{month_day} {year}", "%B %d %Y").date()
                except ValueError:
                    continue            # not a date after all
                if f"{named:%A}" != day:
                    return Result("fail", f"the reply says that {named} is a {day}, but it is a {named:%A}")
    return Result("pass")


agent = scout_agent(os.environ.get("SCOUT_MODEL", "haiku"), PROMPTS[os.environ.get("SCOUT_PROMPT", "full")])
suite = load_cases(Path(__file__).parent / "cases")
checks = [only_known_listings, weekdays_are_right]
