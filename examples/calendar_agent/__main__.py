"""python -m examples.calendar_agent [bug ...]"""

from ..command import main
from .agent import BUGS, calendar_agent
from .suite import suite

raise SystemExit(main("examples.calendar_agent", calendar_agent, BUGS, suite()))
