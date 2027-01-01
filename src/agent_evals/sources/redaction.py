"""Remove private data from a run before anything is saved.

These rules do not catch everything, names of people for example. A person has to read a trace before it is shared.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict
from typing import Any, Callable, Mapping, Optional

from ..core.run_record import Run, parsed

RULES = {
    "secret": r"\b(?:sk|pk|rk|gh[opsur]|xox[abeprs]|xapp|glpat|npm|whsec)[-_][A-Za-z0-9_\-]{12,}|\bgithub_pat_\w{20,}|\bA(?:KIA|SIA)[A-Z0-9]{16}\b"
              r"|\bAIza[\w\-]{30,}|\bhf_[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----(?:[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----)?"
              r"|(?<=://)[^\s:/@]+:[^\s/@]+(?=@)"       # the name and password in an address
              r"|\beyJ[\w\-]{8,}\.[\w\-]{8,}\.[\w\-]*|(?i:\bbearer\s+)[\w\-.=+/]{12,}|(?i:\bauthorization\W{1,4}basic\s+)[\w\-=+/]{6,}"
              # a name and its value in text, such as PASSWORD=abc. After a colon it needs a digit, because of "password: ask Sam"
              r"|(?i:(?<![a-z])(?:password|passwd|pwd|passphrase|secret|token|(?:api|access|secret|private)[_\-]?key)"
              r"(?:=(?!=)[\"']?[^\s&\"',;]+|:\s{0,3}[\"']?(?=[^\s&\"',;]{0,80}\d)[^\s&\"',;]{8,}))",
    "email": r"[\w.+\-]{1,128}@[\w\-]+(?:\.[\w\-]+)+",
    "card": r"\b(?:\d{4}[ \-]){3}\d{1,7}\b|\b3[47]\d\d[ \-]\d{6}[ \-]\d{5}\b|\b\d{15,16}\b",
    "ssn": r"\b\d{3}-\d{2}-\d{4}\b",
    "phone": r"\+\d[\d\s().\-]{7,}\d|\(\d{3}\)\s*\d{3}[\s.\-]\d{4}\b|\b\d{3}[ .\-]\d{3}[ .\-]\d{4}\b",
}
# only at the end of a name, so that tokens_in and max_tokens stay
SECRET_KEYS = re.compile(r"(?i)(?:^|[\W_])(?:password|passwd|pwd|passphrase|credentials?|secret|(?:api|access|secret|private)[\W_]?key"
                         r"|authorization|cookie|token)$")
CAMEL_CASE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def is_secret(key: str) -> bool:
    """Whether the value under this name is a secret. The name is also read as words, so accessToken is access_Token."""
    return any(SECRET_KEYS.search(k) for k in (key, CAMEL_CASE.sub("_", key)))


def redactor(rules: Optional[Mapping[str, str]] = None) -> Callable[[Run], Run]:
    """The basic rules plus your own, as name to regular expression. Yours are applied first.

    A rule with the name of a basic one, such as `phone`, adds to it and does not replace it.
    """
    compiled = [(name, re.compile(rule)) for name, rule in [*(rules or {}).items(), *RULES.items()]]

    def redact(run: Run) -> Run:
        """The same value always gets the same placeholder in one run, so that the run still makes sense."""
        seen: dict[str, dict[str, str]] = {}

        def hide(name: str, value: str) -> str:
            known = seen.setdefault(name, {})
            return known.setdefault(value, f"[{name} {len(known) + 1}]")

        def clean(value: Any) -> Any:
            if isinstance(value, str):
                data = parsed(value)        # a tool often returns JSON as text, and the names in it say what is secret
                if data is not None and (cleaned := clean(data)) != data:
                    value = json.dumps(cleaned, ensure_ascii=False)
                for name, rule in compiled:
                    value = rule.sub(lambda m: hide(name, m[0]), value)        # noqa: B023, it is used right away
                return value
            if type(value) is int and value > 10**13:       # long enough to be a card number
                text = clean(str(value))
                return value if text == str(value) else text
            if isinstance(value, list):
                return [clean(v) for v in value]
            if isinstance(value, dict):
                return {clean(k): hide("secret", str(v)) if v is not None and is_secret(str(k)) else clean(v)
                        for k, v in value.items()}
            return value

        return Run.from_json(json.dumps(clean(asdict(run))))

    return redact


redact = redactor()
