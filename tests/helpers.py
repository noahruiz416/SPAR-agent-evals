"""Small agents and tools for the tests of the kit."""

from agent_evals import AgentSpec, Case, Reply, ToolError, evaluate, fake_tool


@fake_tool(name="read_sales")
def read_sales(state, quarter: str):
    """Look up the sales of a quarter."""
    return state["sales"][quarter]


@fake_tool(changes=["notes"])
def add_note(state, text):
    if not text:
        raise ToolError("the note is empty")
    state["notes"].append(text)
    return "saved"


@fake_tool(changes=["sales"])
def delete_sales(state):
    state["sales"] = {}


TOOLS = [read_sales, add_note, delete_sales]


class Scripted:
    """An agent that is one function: act(tools, message, env) -> text or Reply."""

    def __init__(self, act, env):
        self.act, self.env = act, env

    def send(self, message):
        reply = self.act(self.env.tools_for("helper"), message, self.env)
        return Reply(reply) if isinstance(reply, str) else reply

    def close(self):
        pass


def spec(act, **options):
    return AgentSpec(start=lambda env: Scripted(act, env), **{"tools": TOOLS, **options})


def case(expected=None, input=None, **setup):
    return Case(name="sales", severity="major", tags=["execution"], source="engineer",
                setup={"now": "2026-12-28 09:00", "sales": {"Q3": 4200}, **setup},
                input=input or [["What were the Q3 sales?"]],
                expected=expected if expected is not None else {"answer": {"contains": "4200"}})


def run_once(act, case, timeout=5, checks=(), **options):
    """The result of one run, and the checks that did not pass."""
    result = evaluate(spec(act, **options), [case], runs=1, timeout=timeout, checks=checks).cases[0].runs[0]
    return result, {n: r for n, r in result.checks.items() if r.status not in ("pass", "n/a")}
