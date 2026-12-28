"""Describe, run and score tests for any agent."""

from .core.cases import Case, CaseError, load_cases
from .core.checks import Result
from .core.environment import Environment, KitError, ToolError, fake_tool
from .core.report import Report
from .core.run_record import Conversation, Run, Step, Turn
from .core.runner import AgentSpec, Reply, evaluate

__all__ = ["AgentSpec", "Case", "CaseError", "Conversation", "Environment", "KitError", "Reply", "Report",
           "Result", "Run", "Step", "ToolError", "Turn", "evaluate", "fake_tool", "load_cases"]
