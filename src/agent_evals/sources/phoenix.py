"""Read conversations from Phoenix, with its own client."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Callable, Iterator, Optional

from ..core.run_record import Run
from .base import Source, is_public_id, join_all
from .redaction import redact as basic_redact
from .spans import turns

ALL = 1_000_000     # the client reads page by page until there is nothing left
BATCH = 25          # trace IDs in one request, so that the address does not get too long


class PhoenixSource(Source):
    """The conversations in one Phoenix project. It only reads.

    client: a `phoenix.client.Client`. Without one, the address and the key come from PHOENIX_COLLECTOR_ENDPOINT and
        PHOENIX_API_KEY, or else it is http://localhost:6006.
    """

    def __init__(self, project: str, client: Any = None, redact: Optional[Callable[[Run], Run]] = basic_redact):
        super().__init__(redact)
        self.project, self.client = project, client or connect()

    def _runs(self, since: Optional[datetime], limit: Optional[int]) -> Iterator[Run]:
        """The newest messages say which conversations to read. Those are then read from their first message on."""
        messages = limit or ALL
        while True:
            roots = self._roots(messages, start_time=since)
            sessions = [(r["attributes"].get("session.id"), r["context"]["trace_id"]) for r in roots]
            # a trace without a session is a conversation of its own
            found: list[tuple[Any, Any]] = list(dict.fromkeys((session, trace if session is None else None) for session, trace in sessions))
            if limit is None or len(found) >= limit or len(roots) < messages:
                break
            messages *= 4       # several of them were from the same conversation
        ids: list[str] = []
        for session, trace in found[:limit]:
            ids += [trace] if session is None else self._session(session)
        yield from self._read(ids)

    def get(self, id: str) -> Optional[Run]:
        """Only reads this one, which is a session ID, or a trace ID if the trace has no session."""
        run = next(self._read(self._session(id) or [id]), None)
        if run:
            return self._clean(run)
        return super().get(id) if is_public_id(id) else None

    def _session(self, session: str) -> list[str]:
        return [r["context"]["trace_id"] for r in self._roots(ALL, attributes={"session.id": session})]

    def _read(self, ids: list[str]) -> Iterator[Run]:
        spans = [span for at in range(0, len(ids), BATCH) for span in self._spans(ALL, trace_ids=ids[at:at + BATCH])]
        spans.sort(key=lambda s: s["start_time"])
        yield from join_all(turns(spans), f"Phoenix project {self.project}")

    def _roots(self, limit: int, **which: Any) -> list[dict]:
        return self._spans(limit, parent_id="null", **which)

    def _spans(self, limit: int, **which: Any) -> list[dict]:
        try:
            return self.client.spans.get_spans(project_identifier=self.project, limit=limit, timeout=60, **which)
        except Exception as error:      # the client has no error of its own, and lets those of httpx through
            raise ValueError(f"could not read the project {self.project!r} from Phoenix: {(str(error).splitlines() or [type(error).__name__])[0]}") from error


def connect() -> Any:
    try:
        from phoenix.client import Client
    except ImportError:
        raise ValueError("reading from Phoenix needs its client: pip install arize-phoenix-client") from None
    return Client()
