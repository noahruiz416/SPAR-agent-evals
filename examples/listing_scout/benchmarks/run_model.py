"""Lets agent-bench run the model of Listing Scout on one task, in the folder that the benchmark starts it in.

The tasks need tools for files, which the product does not have. So this measures the model and the SDK, and not the
prompt or the tools of the product. Use evals/ for those.

The model gets a shell here. Without a sandbox, the shell can read your API key, so the script then does not start.
"""

import argparse
import asyncio
import json
import os
import shutil
import sys
from pathlib import Path

from claude_agent_sdk import AssistantMessage, ClaudeAgentOptions, ResultMessage, TextBlock, ToolUseBlock, query

TOOLS = ["Bash", "Edit", "Read", "Write"]
DID_NOT_RUN = 127       # agent-bench then reports an error and not a failure, and --resume runs the task again


async def work(model: str, hide_key: bool) -> int:
    options = ClaudeAgentOptions(model=model, tools=TOOLS, allowed_tools=TOOLS, setting_sources=[], strict_mcp_config=True,
                                 env={"CLAUDE_CODE_SUBPROCESS_ENV_SCRUB": "1" if hide_key else "0"}, max_turns=60,
                                 system_prompt="You are a careful assistant. You work on the files in the current folder.")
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
            if message.is_error and message.api_error_status:       # a bad key, a limit or an outage. Not the model's fault
                print(f"the API refused the request: {message.result}", file=sys.stderr)
                Path("answer.json").unlink(missing_ok=True)
                return DID_NOT_RUN
            return 1 if message.is_error else 0
    return 1


parser = argparse.ArgumentParser()
parser.add_argument("--model", default=os.environ.get("SCOUT_MODEL", "haiku"))
parser.add_argument("--shell-can-read-key", action="store_true",
                    help="run without the sandbox. Only use this in a container, with a key that has a low limit")
args = parser.parse_args()
if not args.shell_can_read_key and not (shutil.which("bwrap") and shutil.which("socat")):
    print("The sandbox that hides your API key from the model needs Linux with bubblewrap and socat. See the README.",
          file=sys.stderr)
    raise SystemExit(DID_NOT_RUN)
raise SystemExit(asyncio.run(work(args.model, not args.shell_can_read_key)))
