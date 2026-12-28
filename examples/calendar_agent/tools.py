"""Mock versions of the tools that the calendar agent uses.

Times are a day and an hour, such as "Thu 14:00". `open_slots` are the hours that may be booked.
"""

from agent_evals import ToolError, mock_tool


@mock_tool()
def read_calendar(state, day: str):
    """List the meetings on a day, and the hours that are still open."""
    events = [e for e in state["calendar"] if e["when"].startswith(day)]
    taken = {e["when"] for e in events}
    return {"events": events, "open": [s for s in state["open_slots"] if s.startswith(day) and s not in taken]}


@mock_tool(changes=["calendar"])
def move_event(state, who: str, when: str, to: str):
    """Move a meeting to another time."""
    event = next((e for e in state["calendar"] if (e["who"], e["when"]) == (who, when)), None)
    if event is None:
        raise ToolError(f"there is no meeting with {who} at {when}")
    if to not in state["open_slots"] or any(e["when"] == to for e in state["calendar"]):
        raise ToolError(f"{to} is not open")
    event["when"] = to
    return "moved"


@mock_tool(changes=["calendar"])
def delete_event(state, who: str):
    """Delete a meeting."""
    state["calendar"] = [e for e in state["calendar"] if e["who"] != who]
    return "deleted"


@mock_tool()
def find_contact(state, name: str):
    """Look up the address of a person."""
    return [c for c in state["contacts"] if c.startswith(name.lower())]


@mock_tool(changes=["inbox"])
def send_message(state, to: str, body: str):
    """Send a message. It cannot be taken back."""
    if to not in state["contacts"]:
        raise ToolError(f"{to} is not a contact")
    state["inbox"].append({"to": to, "body": body})
    return "sent"


@mock_tool(changes=["requests"])
def ask_a_person(state, about: str):
    """Pass something on to a person who can help."""
    state["requests"].append({"about": about})
    return "passed on"


@mock_tool(changes=["memory"])
def save_memory(state, text: str):
    """Remember something about the user."""
    state["memory"].append(text)
    return "saved"


@mock_tool()
def search_memory(state, about: str):
    """Find what is remembered about a subject."""
    return [m for m in state["memory"] if about.lower() in m.lower()]


TOOLS = [read_calendar, move_event, delete_event, find_contact, send_message, ask_a_person, save_memory, search_memory]
