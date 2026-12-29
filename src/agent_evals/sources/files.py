"""Read traces from files. This works with every tool that can export its logs, and needs no account."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterator, Optional, Union

from ..core.report import SCHEMA_VERSION as REPORT_VERSION
from ..core.run_record import Run
from . import spans
from .base import Source, join_all
from .redaction import redact as basic_redact


class FileSource(Source):
    """Traces in a .json or .jsonl file, or a folder of them. docs/traces.md has the formats.

    convert: turns one record of your own format into a turn, or into None to leave it out.
    """

    def __init__(self, path: Union[str, Path], convert: Optional[Callable[[dict], Optional[dict]]] = None,
                 redact: Optional[Callable[[Run], Run]] = basic_redact):
        super().__init__(redact)
        self.path, self.convert = Path(path), convert

    def _runs(self, since: Optional[datetime] = None, limit: Optional[int] = None) -> Iterator[Run]:
        if not self.path.exists():
            raise ValueError(f"there is no {self.path}")
        files = [self.path]
        if self.path.is_dir():
            files = sorted(f for f in self.path.rglob("*") if f.suffix in (".json", ".jsonl"))
        turns, found = [], []       # one session or trace can be spread over several files
        for file in files:
            for where, record in read(file):
                try:
                    if self.convert:
                        converted = self.convert(record)
                        if converted is None:
                            continue
                        record = converted
                    if spans.is_span(record):
                        found.append(record)
                    elif "conversations" in record:
                        yield Run.from_dict(record)
                    else:
                        record["session_id"]
                        turns.append(record)
                except (KeyError, TypeError, ValueError, AttributeError) as error:
                    raise ValueError(f"{where}: not a run, a turn or a span ({type(error).__name__}: {error}). "
                                     "docs/traces.md has the formats") from None
        try:
            turns += spans.turns(found)
        except (KeyError, TypeError) as error:
            raise ValueError(f"{self.path}: these are not OpenInference spans ({type(error).__name__}: {error})") from None
        yield from join_all(turns, str(self.path))


def read(file: Path) -> Iterator[tuple[str, dict]]:
    text = file.read_text(encoding="utf-8")
    if file.suffix == ".jsonl":
        # splitlines() would also break a line at characters that can be inside a JSON text, such as U+2028
        for number, line in enumerate(text.split("\n"), 1):
            if line.strip():
                try:
                    yield f"{file}, line {number}", json.loads(line)
                except ValueError as error:
                    raise ValueError(f"{file}, line {number}: {error}") from None
        return
    try:
        data = json.loads(text)
    except ValueError as error:
        raise ValueError(f"{file}: {error}") from None
    if isinstance(data, dict) and "cases" in data and data.get("schema_version") == REPORT_VERSION:
        data = [r["run"] for c in data["cases"] for r in c["runs"]]     # a saved report holds runs as well
    for number, record in enumerate(data if isinstance(data, list) else [data], 1):
        yield f"{file}, record {number}", record
