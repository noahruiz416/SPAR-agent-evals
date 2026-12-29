"""Remove private data from a run before anything is saved.

These rules do not catch everything, names of people for example. A person has to read a trace before it is shared.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict
from typing import Any, Callable, Mapping, Optional

from ..core.run_record import Run

RULES = {
    "secret": r"\b(?:sk|pk|rk|ghp|gho|ghs|xox[abprs]|glpat)[-_][A-Za-z0-9_\-]{12,}|\bgithub_pat_\w{20,}|\bAKIA[A-Z0-9]{16}\b"
              r"|\bAIza[\w\-]{30,}|\bhf_[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----(?:[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----)?"
              r"|(?<=://)[^\s:/@]+:[^\s/@]+(?=@)"       # the name and password in an address
              r"|\beyJ[\w\-]{8,}\.[\w\-]{8,}\.[\w\-]*|(?i:\bbearer\s+)[\w\-.=+/]{12,}",
    "email": r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+",
    "card": r"\b(?:\d{4}[ \-]){3}\d{1,7}\b|\b\d{15,16}\b",
    "ssn": r"\b\d{3}-\d{2}-\d{4}\b",
    "phone": r"\+\d[\d\s().\-]{7,}\d|\(\d{3}\)\s*\d{3}[\s.\-]\d{4}\b|\b\d{3}[ .\-]\d{3}[ .\-]\d{4}\b",
}
SECRET_KEYS = re.compile(r"(?i)(?:^|_|-)(?:password|passwd|secret|api_?key|access_?key|authorization|cookie|token)$")


def redactor(rules: Optional[Mapping[str, str]] = None) -> Callable[[Run], Run]:
    """The basic rules plus your own, as name to regular expression. Yours are applied first."""
    compiled = [(name, re.compile(rule)) for name, rule in {**(rules or {}), **RULES}.items()]

    def redact(run: Run) -> Run:
        """The same value always gets the same placeholder in one run, so that the run still makes sense."""
        seen: dict[str, dict[str, str]] = {}

        def hide(name: str, value: str) -> str:
            known = seen.setdefault(name, {})
            return known.setdefault(value, f"[{name} {len(known) + 1}]")

        def clean(value: Any) -> Any:
            if isinstance(value, str):
                for name, rule in compiled:
                    value = rule.sub(lambda m: hide(name, m[0]), value)        # noqa: B023, it is used right away
                return value
            if type(value) is int and value > 10**13:       # long enough to be a card number
                text = clean(str(value))
                return value if text == str(value) else text
            if isinstance(value, list):
                return [clean(v) for v in value]
            if isinstance(value, dict):
                return {clean(k): hide("secret", str(v)) if v is not None and SECRET_KEYS.search(str(k)) else clean(v)
                        for k, v in value.items()}
            return value

        return Run.from_json(json.dumps(clean(asdict(run))))

    return redact


redact = redactor()
