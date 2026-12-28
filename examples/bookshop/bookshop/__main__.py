"""Chat with the agent in the terminal, as a customer called Ana: python -m bookshop"""

from datetime import date
from pathlib import Path
from uuid import uuid4

from .agent import Chat
from .chat_log import ask_and_log
from .models import load_model, model_name
from .shop import open_sample_shop

chat, session = Chat(load_model(model_name()), open_sample_shop("bookshop.db").tools, date.today()), uuid4().hex[:8]
print(f"Model: {model_name()}. Try `When does The Quiet Harbor arrive?` or `Please cancel my order.` Ctrl-D ends the chat.")
while True:
    try:
        text = input("\nyou: ").strip()
    except (EOFError, KeyboardInterrupt):
        print(f"\nThe chat is in chats.jsonl, as session {session}.")
        break
    if text:
        print("shop:", ask_and_log(chat, text, session, Path("chats.jsonl")))
