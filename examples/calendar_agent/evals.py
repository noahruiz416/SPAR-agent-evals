"""What `agent-evals run examples.calendar_agent.evals` runs."""

from .agent import calendar_agent
from .suite import suite as make_suite

agent = calendar_agent()
suite = make_suite()
