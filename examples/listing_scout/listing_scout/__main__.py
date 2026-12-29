"""A chat in the terminal. Each message is also written to chats.jsonl, with the tool calls."""

import asyncio
import json
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .agent import ModelError, Scout
from .market import Market


async def chat() -> None:
    model, session = os.environ.get("SCOUT_MODEL", "haiku"), uuid.uuid4().hex[:8]
    scout = Scout(Market().tools(), datetime.now(), model)
    try:
        while True:
            print("\nYou: ", end="", flush=True)
            text = (await asyncio.to_thread(sys.stdin.readline)).strip()
            if not text:
                return
            time = datetime.now(timezone.utc).isoformat()
            turn = await scout.ask(text)
            print(f"\nScout: {turn.text}")
            line = {"session_id": session, "time": time, "input": text, "output": turn.text, "steps": turn.steps,
                    "versions": {"model": model}}
            with Path("chats.jsonl").open("a", encoding="utf-8") as log:
                log.write(json.dumps(line) + "\n")
    finally:
        await scout.close()


try:
    asyncio.run(chat())
except ModelError as error:
    sys.exit(f"The model did not answer: {error}\nThe README explains how to add your credentials.")
