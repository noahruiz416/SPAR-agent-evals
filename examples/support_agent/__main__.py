"""python -m examples.support_agent [bug ...]"""

from ..command import main
from .adapter import asked_before_refund, support_agent
from .agent import BUGS
from .suite import suite

raise SystemExit(main("examples.support_agent", support_agent, BUGS, suite(), [asked_before_refund]))
