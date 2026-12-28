"""What `agent-evals run examples.support_agent.evals` runs."""

from .adapter import asked_before_refund, support_agent
from .suite import suite as make_suite

agent = support_agent()
suite = make_suite()
checks = [asked_before_refund]
