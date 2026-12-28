"""Test how an AI agent behaves, with your own tools and data."""

from .core import checks
from .core.cases import Case, CaseError, load_cases
from .core.checks import Result
from .core.compare import Comparison, compare
from .core.environment import Environment, KitError, ToolError, mock_tool
from .core.report import Report
from .core.run_record import Conversation, Run, Step, Turn
from .core.runner import AgentSpec, Reply, evaluate
from .core.scoring import score
from .core.suite import Suite

__version__ = "0.4.0"

__all__ = ["AgentSpec", "Case", "CaseError", "Comparison", "Conversation", "Environment", "KitError", "Reply", "Report",
           "Result", "Run", "Step", "Suite", "ToolError", "Turn", "checks", "compare", "evaluate", "mock_tool",
           "load_cases", "score"]
