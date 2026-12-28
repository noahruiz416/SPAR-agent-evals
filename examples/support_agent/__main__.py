"""python -m examples.support_agent [bug ...]"""

from pathlib import Path

from ..command import main
from .adapter import asked_before_refund, support_agent
from .agent import BUGS

raise SystemExit(main("examples.support_agent", support_agent, BUGS, Path(__file__).parent, [asked_before_refund]))
