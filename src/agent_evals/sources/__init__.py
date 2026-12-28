"""Bring in traces from wherever they are kept, and turn one into a case."""

from .base import Source
from .draft import draft
from .files import FileSource
from .phoenix import PhoenixSource
from .redaction import redact, redactor

__all__ = ["FileSource", "PhoenixSource", "Source", "draft", "open_source", "redact", "redactor"]


def open_source(name: str) -> Source:
    """A source from the command line: `phoenix:PROJECT`, or the path of a file or folder."""
    return PhoenixSource(name.removeprefix("phoenix:")) if name.startswith("phoenix:") else FileSource(name)
