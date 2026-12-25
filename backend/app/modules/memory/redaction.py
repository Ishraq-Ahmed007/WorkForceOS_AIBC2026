"""Remove secrets and contact details from text before it is stored as organizational memory.

Replaces with "[redacted]":
  * API keys and tokens: sk-..., sk-ant-..., ghp_..., github_pat_..., AKIA... (AWS)
  * values after password / passwd / pwd / secret / token / api key labels
  * email addresses
  * phone numbers (9 or more digits; dates such as 2026-12-04 are kept)

No filter can find every personal detail in free text, so the UI also warns
managers that lessons are shared with the whole organization.
"""
import re

REDACTED = "[redacted]"

_KEYS = re.compile(r"\b(?:sk-ant-[A-Za-z0-9_-]{8,}|sk-[A-Za-z0-9_-]{10,}|ghp_[A-Za-z0-9]{10,}"
                   r"|github_pat_[A-Za-z0-9_]{10,}|AKIA[0-9A-Z]{16})")
_LABELLED = re.compile(r"(?i)\b(password|passwd|pwd|secret|token|api[ _-]?key)(\s*(?:is|=|:)\s*)(\S+)")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
_PHONE = re.compile(r"\+?\d[\d\s().-]{7,}\d")


MASK = "█"


def mask(text: str) -> str:
    """Hide the same details as `redact`, but keep every other character in its place.

    For text sent to an online AI: positions in the masked text are positions in the original.
    """
    def hide(m: re.Match) -> str:
        return MASK * len(m.group(0))

    text = _KEYS.sub(hide, text)
    text = _LABELLED.sub(lambda m: m.group(1) + m.group(2) + MASK * len(m.group(3)), text)
    text = _EMAIL.sub(hide, text)
    return _PHONE.sub(lambda m: hide(m) if sum(c.isdigit() for c in m.group(0)) >= 9 else m.group(0), text)


def redact(text: str) -> tuple[str, int]:
    """Return (clean text, number of replacements)."""
    count = 0

    def sub(pattern: re.Pattern, value: str, repl) -> str:
        nonlocal count
        result, n = pattern.subn(repl, value)
        count += n
        return result

    text = sub(_KEYS, text, REDACTED)
    text = sub(_LABELLED, text, lambda m: f"{m.group(1)}{m.group(2)}{REDACTED}")
    text = sub(_EMAIL, text, REDACTED)

    def phone(m: re.Match) -> str:
        nonlocal count
        if sum(c.isdigit() for c in m.group(0)) < 9:
            return m.group(0)  # e.g. a date or a short number
        count += 1
        return REDACTED

    text = _PHONE.sub(phone, text)
    return text, count
