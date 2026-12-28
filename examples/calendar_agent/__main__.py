"""python -m examples.calendar_agent [bug ...]"""

from pathlib import Path

from ..command import main
from .agent import BUGS, calendar_agent

raise SystemExit(main("examples.calendar_agent", calendar_agent, BUGS, Path(__file__).parent))
