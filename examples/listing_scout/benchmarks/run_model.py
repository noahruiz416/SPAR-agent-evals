"""Lets agent-bench run the model of Listing Scout on one task, in the folder that the benchmark starts it in.

The tasks need tools for files, which the product does not have. So this measures the model and the SDK, and not the
prompt or the tools of the product. Use evals/ for those.
"""

import argparse
import asyncio
import json
import os
from pathlib import Path

from claude_agent_sdk import AssistantMessage, ClaudeAgentOptions, ResultMessage, TextBlock, ToolUseBlock, query

TOOLS = ["Bash", "Edit", "Read", "Write"]


async def work(model: str) -> int:
    options = ClaudeAgentOptions(model=model, tools=TOOLS, allowed_tools=TOOLS, setting_sources=[], strict_mcp_config=True,
                                 max_turns=60, system_prompt="You are a careful assistant. You work on the files in the current folder.")
    async for message in query(prompt=Path("TASK.md").read_text(encoding="utf-8"), options=options):
        if isinstance(message, AssistantMessage):
            for block in message.content:       # the benchmark keeps this for the trials that fail
                if isinstance(block, TextBlock):
                    print(block.text)
                elif isinstance(block, ToolUseBlock):
                    print(block.name, json.dumps(block.input)[:300])
        elif isinstance(message, ResultMessage):
            used = message.usage or {}
            read = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
            Path(os.environ["BENCH_USAGE"]).write_text(json.dumps({
                "tokens_in": sum(used.get(k) or 0 for k in read), "tokens_out": used.get("output_tokens"),
                "cost": message.total_cost_usd}))
            return 1 if message.is_error else 0
    return 1


parser = argparse.ArgumentParser()
parser.add_argument("--model", default=os.environ.get("SCOUT_MODEL", "haiku"))
raise SystemExit(asyncio.run(work(parser.parse_args().model)))
