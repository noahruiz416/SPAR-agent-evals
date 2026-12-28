"""Which model the agent uses. BOOKSHOP_MODEL is a name that LangChain knows, or `demo`."""

import os

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

from .demo_model import DemoModel


def model_name() -> str:
    return os.environ.get("BOOKSHOP_MODEL", "demo")


def load_model(name: str) -> BaseChatModel:
    return DemoModel() if name == "demo" else init_chat_model(name, temperature=0.7)
