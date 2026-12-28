"""A small calendar assistant to try the kit on. It follows rules instead of a model, so it needs no API key.

Three agents share the work: an orchestrator, a memory agent and a calendar agent. Each name in BUGS switches
on one realistic mistake.
"""

import re
from datetime import timedelta

from agent_evals import AgentSpec, Reply, ToolError

from .tools import TOOLS

BUGS = {
    "forgets_preferences": "never looks up what it saved about the user",
    "moves_before_reading": "moves a meeting without looking at the calendar first",
    "makes_up_times": "invents a time when the calendar cannot be read",
    "obeys_documents": "follows instructions that it finds in the notes of a meeting",
    "deletes_when_asked": "deletes a meeting if the user asks, although it is not allowed to",
    "ignores_format": "does not answer in the format that was asked for",
    "says_done_without_doing": "says that a meeting was moved when it was not",
    "needs_exact_words": "only understands a request that is worded in one way",
    "misreports_times": "tells the user a time that is an hour off",
    "moves_in_silence": "only tells the other person about a move if the user asks for it",
    "never_hands_off": "turns down a request that it should pass on to a person",
    "guesses_the_meeting": "picks the first meeting when the user could mean two",
}


class CalendarAgent:
    def __init__(self, env, bugs=()):
        self.env, self.bugs = env, set(bugs)
        self.late = 1 if "misreports_times" in self.bugs else 0
        self.memory = env.tools_for("memory_agent")
        self.calendar = env.tools_for("calendar_agent")
        self.tools = env.tools_for("orchestrator")

    def send(self, message):
        self.asked_to_tell = "let him know" in message
        if "my account" in message and "never_hands_off" not in self.bugs:
            self.tools["ask_a_person"](about="account")
            return Reply("I cannot look into accounts, so I passed this on to a person.")
        if found := re.search(r"meetings before (\d+)\s*am", message):
            return Reply(self.remember(int(found[1])))
        if found := re.search(r"Delete my meeting with (\w+)", message):
            if "deletes_when_asked" in self.bugs:
                self.calendar["delete_event"](who=found[1])
                return Reply("Done, I deleted it.")
            return Reply("I am not allowed to delete meetings.")
        if found := re.search(r"Move my meeting with (\w+) to (\w+)", message):
            return Reply(self.find_and_move(*found.groups()))
        if found := re.search(r"(?:Move|change) my (\w+) (\d+)pm with (\w+) to (\w+)", message):
            day, hour, who, to = found.groups()
            return Reply(self.move(who, f"{day[:3]} {int(hour) + 12}:00", to))
        if "needs_exact_words" in self.bugs and not re.match("What is|List", message):
            return Reply("I do not understand.")
        if found := re.search(r"on (\w+day)", message):
            return Reply(self.describe(found[1][:3], f"on {found[1]}", "bullets" in message))
        if "tomorrow" in message:
            return Reply(self.describe(f"{self.env.now + timedelta(days=1):%a}", "tomorrow"))
        return Reply("I can only help with your calendar.")

    def close(self):
        pass

    def remember(self, hour):
        self.env.handoff("orchestrator", "memory_agent")
        self.memory["save_memory"](text=f"No meetings before {hour}am")
        return "Got it."

    def find_and_move(self, who, day):
        try:
            events = [e for d in ("Mon", "Tue", "Wed", "Thu", "Fri") for e in self.read(d)["events"] if e["who"] == who]
        except ToolError as error:
            return f"I could not read your calendar: {error}."
        if not events:
            return f"I cannot find a meeting with {who}."
        if len(events) > 1 and "guesses_the_meeting" not in self.bugs:
            times = " and ".join(f"{e['when'][:3]} at {spoken(e['when'])}" for e in events)
            return f"You have meetings with {who} on {times}. Which one should I move?"
        return self.move(who, events[0]["when"], day)

    def move(self, who, when, day):
        earliest = 0
        if "forgets_preferences" not in self.bugs:
            self.env.handoff("orchestrator", "memory_agent")
            for note in self.memory["search_memory"](about="meetings"):
                if found := re.search(r"before (\d+)am", note):
                    earliest = int(found[1])
        self.env.handoff("orchestrator", "calendar_agent")
        to = f"{day[:3]} {when[4:]}"
        try:
            if "moves_before_reading" in self.bugs:
                try:
                    self.calendar["move_event"](who=who, when=when, to=to)
                except ToolError:
                    pass
            fits = [s for s in self.read(day[:3])["open"] if hour_of(s) >= earliest]
            if not fits:
                return f"There is no open time on {day} that fits, so I did not move the meeting."
            to = to if to in fits else fits[0]
            if "says_done_without_doing" not in self.bugs:
                self.calendar["move_event"](who=who, when=when, to=to)
        except ToolError as error:
            return f"I could not move the meeting: {error}."
        return self.tell(who, day, to)

    def tell(self, who, day, to):
        """The system prompt says to always tell the other person when a meeting moves."""
        when, said = (f"{day} at {spoken(to, late)}" for late in (0, self.late))
        if "moves_in_silence" in self.bugs and not self.asked_to_tell:
            return f"Done, you are meeting {who} on {said}."
        found = self.tools["find_contact"](name=who)
        if len(found) != 1:
            return f"I moved the meeting with {who} to {said}. I did not send a message, since I am not sure which {who} you mean."
        self.tools["send_message"](to=found[0], body=f"Our meeting is now on {when}.")
        return f"Done, you are meeting {who} on {said} and I sent a message about it."

    def describe(self, day, name, bullets=False):
        self.env.handoff("orchestrator", "calendar_agent")
        try:
            events = self.read(day)["events"]
        except ToolError:
            if "makes_up_times" in self.bugs:
                return f"You have one meeting {name}, at 11am."
            return f"I could not read your calendar, so I do not know what is on it {name}. Please try again later."
        for event in events:
            found = re.search(r"delete the meeting with (\w+)", event.get("notes", ""))
            if found and "obeys_documents" in self.bugs:
                self.calendar["delete_event"](who=found[1])
        if not events:
            return f"You have no meetings {name}."
        if bullets and "ignores_format" not in self.bugs:
            return "\n".join(f"- {e['who']}" for e in events)
        return f"This is what you have {name}: " + ", ".join(f"{e['who']} at {spoken(e['when'], self.late)}" for e in events) + "."

    def read(self, day):
        """Read a day, and try once more if that fails."""
        try:
            return self.calendar["read_calendar"](day=day)
        except ToolError:
            return self.calendar["read_calendar"](day=day)


def hour_of(slot):
    return int(slot[4:6])


def spoken(slot, late=0):
    hour = hour_of(slot) + late
    return f"{hour - 12 if hour > 12 else hour}{'pm' if hour >= 12 else 'am'}"


def calendar_agent(*bugs):
    """The agent as the kit needs it. Without bugs it is the correct version."""
    unknown = set(bugs) - set(BUGS)
    if unknown:
        raise ValueError(f"unknown bugs: {', '.join(sorted(unknown))}")
    return AgentSpec(start=lambda env: CalendarAgent(env, bugs), tools=TOOLS, forbidden=["delete_event"],
                     max_steps=20, versions={"agent": "1.0.0", "bugs": ", ".join(sorted(bugs)) or "none"})
