"""Deterministic rules for PromiseDesk extraction.

This module never calls a model. It finds commitments, the words they came from,
a requested date and the skills a plain message suggests.
"""
from dataclasses import dataclass
from datetime import date, timedelta
import re

WEEKDAYS: dict[str, int] = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6,
    "সোমবার": 0, "মঙ্গলবার": 1, "বুধবার": 2, "বৃহস্পতিবার": 3, "শুক্রবার": 4, "শনিবার": 5, "রবিবার": 6,
}
RELATIVE_DAYS = {"today": 0, "আজ": 0, "tomorrow": 1, "আগামীকাল": 1}
SPLITTER = re.compile(r"(?:;|\n|,|\band\b|এবং)", re.IGNORECASE)


@dataclass(frozen=True)
class Extracted:
    title: str
    source_phrase: str
    source_start: int
    source_end: int
    requested_date: date | None
    needed_skills: tuple[str, ...]
    estimated_hours: float
    explanation: str


SKILL_HINTS: tuple[tuple[re.Pattern[str], tuple[str, ...], float, str], ...] = (
    (re.compile(r"demo|ডেমো|প্রদর্শন", re.I), ("UI/UX Design", "Product Management"), 8, "a product demo needs design and product time"),
    (re.compile(r"train|training|প্রশিক্ষণ", re.I), ("Technical Writing", "Product Management"), 6, "training needs a clear guide and someone who knows the product"),
    (re.compile(r"document|docs|report|write|লেখা|প্রতিবেদন", re.I), ("Technical Writing",), 4, "written work needs technical writing"),
    (re.compile(r"design|ui|wireframe|ডিজাইন", re.I), ("UI/UX Design",), 8, "design work needs a designer"),
    (re.compile(r"test|qa|টেস্ট", re.I), ("Testing/QA",), 6, "testing needs someone who can check quality"),
    (re.compile(r"api|backend|website|app|server|ওয়েব", re.I), ("Python", "FastAPI"), 12, "building an app needs engineering time"),
)


def _find_date(text: str, today: date) -> date | None:
    iso = re.search(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)", text)
    if iso:
        try:
            return date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
        except ValueError:
            pass
    lower = text.lower()
    for word, days in RELATIVE_DAYS.items():
        if re.search(rf"\b{re.escape(word)}\b", lower):
            return today + timedelta(days=days)
    for word, weekday in WEEKDAYS.items():
        if word in lower:
            delta = (weekday - today.weekday()) % 7
            return today + timedelta(days=delta)
    return None


def _clauses(text: str) -> list[tuple[int, int, str]]:
    found: list[tuple[int, int, str]] = []
    start = 0
    for match in SPLITTER.finditer(text):
        found.append((start, match.start(), text[start:match.start()]))
        start = match.end()
    found.append((start, len(text), text[start:]))
    result = []
    for begin, end, raw in found:
        piece = raw.strip(" \t\r\n.-")
        lead = len(raw) - len(raw.lstrip(" \t\r\n.-"))
        if len(piece) >= 8:
            result.append((begin + lead, begin + lead + len(piece), piece))
    return result


def _clean_title(phrase: str) -> str:
    original = phrase.strip()
    if re.search(r"train|training|প্রশিক্ষণ", original, re.I):
        return "staff training"
    if re.search(r"demo|ডেমো|প্রদর্শন", original, re.I):
        return "Bangla product demo" if re.search(r"বাংলা|bangla", original, re.I) else "product demo"
    text = re.sub(r"^(?:can you|could you|please|we need|we want|i need|need to|the client wants)\s+", "", original, flags=re.I)
    text = re.sub(r"^(?:deliver|provide|build|make|prepare|complete|do)\s+", "", text, flags=re.I)
    text = re.sub(r"\b(?:by|before|until)\s+(?:next\s+)?[\w-]+(?:\s+\w+)?$", "", text, flags=re.I)
    text = re.sub(r"^(?:a|an|the|our|your)\s+", "", text, flags=re.I)
    return text.strip(" .,:;?-")[:160] or original[:160]


def extract(text: str, skills: list[str], today: date | None = None) -> list[Extracted]:
    """Return commitments in message order, with offsets into the original text."""
    base = today or date.today()
    wanted_date = _find_date(text, base)
    known = {s.casefold(): s for s in skills}
    results: list[Extracted] = []
    for begin, end, phrase in _clauses(text):
        if _find_date(phrase, base) is not None and len(phrase.split()) <= 4:
            continue
        hints = [(names, hours, why) for pattern, names, hours, why in SKILL_HINTS if pattern.search(phrase)]
        names, hours, why = hints[0] if hints else ((), 4.0, "no skill was named in the message")
        matched = tuple(dict.fromkeys(known[n.casefold()] for n in names if n.casefold() in known))
        if not matched:
            why += "; add the needed skills to this workspace so a date can be checked"
        results.append(Extracted(
            title=_clean_title(phrase), source_phrase=phrase, source_start=begin, source_end=end,
            requested_date=wanted_date, needed_skills=matched, estimated_hours=hours,
            explanation=why,
        ))
    return results
