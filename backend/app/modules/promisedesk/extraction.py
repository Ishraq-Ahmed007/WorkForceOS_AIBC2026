"""Deterministic rules for PromiseDesk extraction.

This module never calls a model. It finds commitments, the words they came from,
a requested date and the skills a plain message suggests.

Dates: each commitment uses the date in its own words. Without one, it borrows
the next date in the same sentence ("a demo and training by Thursday"), then the
one before it, and says so. A date is never borrowed from another sentence.
"""
from dataclasses import dataclass
from datetime import date, timedelta
import re

WEEKDAYS: dict[str, int] = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6,
    "সোমবার": 0, "মঙ্গলবার": 1, "বুধবার": 2, "বৃহস্পতিবার": 3, "শুক্রবার": 4, "শনিবার": 5, "রবিবার": 6, "রোববার": 6,
}
RELATIVE_DAYS = {"today": 0, "আজকে": 0, "আজ": 0, "tomorrow": 1, "আগামীকাল": 1}
# য় can be typed as one character or as two, so both spellings are accepted
_YA = "(?:\u09df|\u09af\u09bc)"
MONTHS: tuple[str, ...] = (
    f"jan(?:uary)?|জানু{_YA}ারি", f"feb(?:ruary)?|ফেব্রু{_YA}ারি", "mar(?:ch)?|মার্চ", "apr(?:il)?|এপ্রিল",
    "may|মে", "june?|জুন", "july?|জুলাই", "aug(?:ust)?|আগস্ট", "sep(?:t(?:ember)?)?|সেপ্টেম্বর",
    "oct(?:ober)?|অক্টোবর", "nov(?:ember)?|নভেম্বর", "dec(?:ember)?|ডিসেম্বর",
)
_MONTH = "|".join(f"(?P<m{i}>{names})" for i, names in enumerate(MONTHS, start=1))
_YEAR = r"(?:,?\s+(?P<year>\d{4}))?"
_END = r"(?:ের|র|তে)?(?![A-Za-z\u0980-\u09ff])"  # the word stops here; Bangla case endings are allowed
_ISO = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")
_DAY_MONTH = re.compile(rf"(?<!\d)(?P<day>\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?(?:{_MONTH}){_END}{_YEAR}", re.I)
_MONTH_DAY = re.compile(rf"(?<![A-Za-z])(?:{_MONTH})\s+(?P<day>\d{{1,2}})(?:st|nd|rd|th)?(?!\d){_YEAR}", re.I)
_WEEKDAY = re.compile(r"(?:\b(?:" + "|".join(w for w in WEEKDAYS if w.isascii()) + r")\b|(?:"
                      + "|".join(w for w in WEEKDAYS if not w.isascii()) + r")(?:ের|ে)?)", re.I)
_RELATIVE = re.compile(r"(?<![A-Za-z\u0980-\u09ff])(?:" + "|".join(RELATIVE_DAYS) + ")" + _END, re.I)

SENTENCE_END = re.compile(r"(?:[.?!।]+(?=\s|$)|\n)")
SPLITTER = re.compile(r"(?:;|,(?!\s*\d{4}\b)|\band\b|এবং)", re.IGNORECASE)
DATE_FILLER = re.compile(r"\b(?:by|before|until|on|the|this|next|of|end)\b|মধ্যে|আগে|[\W\d_]", re.IGNORECASE)
SMALL_TALK = re.compile(r"^[^A-Za-z\u0980-\u09ff]*(?:hi|hello|hey|dear|thanks|thank you|hope|"  # emoji may come first
                        r"good (?:morning|afternoon|evening)|best|regards|kind regards|assalamu|salam|"
                        r"ধন্যবাদ|আসসালামু|সালাম|হ্যালো|আশা করি)(?![A-Za-z\u0980-\u09ff])", re.IGNORECASE)


NON_REQUEST = re.compile(
    r"^(?:(?:talk|speak|see you)\s+soon|take care|"
    r"(?:everything|it|this|that)\s+(?:looks|sounds|seems|is|was)\s+"
    r"(?:great|good|perfect|fine|okay|ok)|"
    r"[^.!?]+\s+went\s+(?:great|well|perfectly))[\s.!?]*$",
    re.IGNORECASE
)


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


# Each hint lists skill sets in order of preference; the first one this workspace knows is used.
SKILL_HINTS: tuple[tuple[re.Pattern[str], tuple[tuple[str, ...], ...], float, str], ...] = (
    (re.compile(r"\bdemos?\b|\bvideos?\b|ডেমো|প্রদর্শন|ভিডিও", re.I),
     (("Video Editing",), ("UI/UX Design", "Product Management")), 8, "a product demo needs production time"),
    (re.compile(r"\btrain(?:ing|er|ers)?\b|\bworkshops?\b|প্রশিক্ষণ|ট্রেনিং", re.I),
     (("Training",), ("Technical Writing", "Product Management")), 6, "training needs someone who can teach it"),
    (re.compile(r"\bdocument(?:s|ation)?\b|\bdocs\b|\breports?\b|\bwrit(?:e|ing)\b|\bscripts?\b|লেখা|প্রতিবেদন", re.I),
     (("Script Writing",), ("Technical Writing",)), 4, "written work needs a writer"),
    (re.compile(r"\bdesigns?\b|\bui\b|\bwireframes?\b|\blogos?\b|\bbrochures?\b|\bposters?\b|ডিজাইন|লোগো", re.I),
     (("Graphic Design",), ("UI/UX Design",)), 8, "design work needs a designer"),
    (re.compile(r"\btest(?:s|ing)?\b|\bqa\b|টেস্ট", re.I),
     (("Testing/QA",),), 6, "testing needs someone who can check quality"),
    (re.compile(r"\bapis?\b|\bbackend\b|\bwebsites?\b|\bapps?\b|\bservers?\b|ওয়েব", re.I),
     (("Python", "FastAPI"), ("Web Development",)), 12, "building software needs engineering time"),
)


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def find_dates(text: str, today: date) -> list[tuple[int, int, date]]:
    """Every date in the text as (start, end, date), in reading order."""
    found: list[tuple[int, int, date]] = []

    def add(match: re.Match[str], value: date | None) -> None:
        if value is not None and not any(match.start() < e and s < match.end() for s, e, _ in found):
            found.append((match.start(), match.end(), value))

    for m in _ISO.finditer(text):
        add(m, _safe_date(int(m[1]), int(m[2]), int(m[3])))
    for pattern in (_DAY_MONTH, _MONTH_DAY):
        for m in pattern.finditer(text):
            month = next(i for i in range(1, 13) if m.group(f"m{i}"))
            value = _safe_date(int(m["year"] or today.year), month, int(m["day"]))
            if value is not None and not m["year"] and value < today:
                value = _safe_date(today.year + 1, month, int(m["day"]))  # "5 January" said in December
            add(m, value)
    for m in _RELATIVE.finditer(text):
        add(m, today + timedelta(days=RELATIVE_DAYS[m[0].lower()]))
    for m in _WEEKDAY.finditer(text):
        weekday = next(n for w, n in WEEKDAYS.items() if m[0].lower().startswith(w))
        add(m, today + timedelta(days=(weekday - today.weekday()) % 7))
    return sorted(found)


def _split(text: str, pattern: re.Pattern[str], offset: int = 0) -> list[tuple[int, str]]:
    parts, start = [], 0
    for match in pattern.finditer(text):
        # a sentence keeps its own "?" so the stored source words match what the client wrote
        stop = match.end() if pattern is SENTENCE_END else match.start()
        parts.append((offset + start, text[start:stop]))
        start = match.end()
    parts.append((offset + start, text[start:]))
    return parts


def split_sentences(text: str) -> list[tuple[int, str]]:
    """(offset, sentence) for each sentence."""
    return _split(text, SENTENCE_END)


def is_weekday(words: str) -> bool:
    return _WEEKDAY.fullmatch(words.strip()) is not None


def split_clauses(offset: int, sentence: str) -> list[tuple[int, int, str]]:
    result = []
    for begin, raw in _split(sentence, SPLITTER, offset):
        piece = raw.strip(" \t\r\n.-")
        lead = len(raw) - len(raw.lstrip(" \t\r\n.-"))
        if piece:
            result.append((begin + lead, begin + lead + len(piece), piece))
    return result


def _is_only_a_date(phrase: str, today: date) -> bool:
    dates = find_dates(phrase, today)
    if not dates:
        return False
    for start, end, _ in reversed(dates):
        phrase = phrase[:start] + " " + phrase[end:]
    return not DATE_FILLER.sub("", phrase)


def _clean_title(phrase: str) -> str:
    original = phrase.strip()
    if re.search(r"train|training|প্রশিক্ষণ", original, re.I):
        return "Staff training"
    if re.search(r"demo|ডেমো|প্রদর্শন", original, re.I):
        return "Bangla product demo" if re.search(r"বাংলা|bangla", original, re.I) else "Product demo"
    text = re.sub(r"^(?:can you|could you|please|(?:we|i) (?:also )?(?:need|want)|need to|the client wants)\s+", "", original, flags=re.I)
    text = re.sub(r"^(?:deliver|provide|send|build|make|prepare|complete|do)\s+", "", text, flags=re.I)
    text = re.sub(r"\b(?:by|before|until)\s+(?:next\s+)?[\w-]+(?:\s+\w+)?$", "", text, flags=re.I)
    text = re.sub(r"^(?:a|an|the|our|your)\s+", "", text, flags=re.I)
    title = text.strip(" .,:;?-")[:160] or original[:160]
    return title[:1].upper() + title[1:]


def needs(phrase: str, known: dict[str, str]) -> tuple[tuple[str, ...], float, str]:
    for pattern, options, hours, why in SKILL_HINTS:
        if pattern.search(phrase):
            for names in options:
                matched = tuple(known[n.casefold()] for n in names if n.casefold() in known)
                if matched:
                    return matched, hours, why
            return (), hours, why
    return (), 4.0, "no skill was named in the message"


def hours_for(skill: str) -> float:
    """The usual size of a job that needs this skill."""
    return next((hours for _, options, hours, _ in SKILL_HINTS if any(skill in names for names in options)), 4.0)


def date_in_sentence(text: str, begin: int, end: int, today: date) -> date | None:
    """A date borrowed from the sentence around text[begin:end]: the next one, else the one before."""
    for offset, sentence in _split(text, SENTENCE_END):
        if offset <= begin < offset + max(len(sentence), 1):
            dates = [(offset + s, d) for s, _, d in find_dates(sentence, today)]
            later = [d for at, d in dates if at >= end]
            earlier = [d for at, d in dates if at < begin]
            if later:
                return later[0]
            if earlier:
                first_at, first_day = next(
                    (at, day) for at, day in dates if at < begin
                )
                if not DATE_FILLER.sub("", text[offset:first_at]):
                    return first_day
            return None
    return None


def extract(text: str, skills: list[str], today: date | None = None) -> list[Extracted]:
    """Return commitments in message order, with offsets into the original text."""
    base = today or date.today()
    known = {s.casefold(): s for s in skills}
    results: list[Extracted] = []
    for offset, sentence in _split(text, SENTENCE_END):
        dates = [(offset + s, d) for s, _, d in find_dates(sentence, base)]
        for begin, end, phrase in split_clauses(offset, sentence):
            matched, hours, why = needs(phrase, known)
            hinted = any(pattern.search(phrase) for pattern, *_ in SKILL_HINTS)
            if (NON_REQUEST.fullmatch(phrase)
                    or _is_only_a_date(phrase, base)
                    or (not hinted and (len(phrase) < 8 or SMALL_TALK.match(phrase)))):
                continue
            own = [d for at, d in dates if begin <= at < end]
            wanted = own[0] if own else date_in_sentence(text, begin, end, base)
            explanation = why
            if not matched:
                explanation += "; add the needed skills to this workspace so a date can be checked"
            if wanted is not None and not own:
                explanation += "; its date comes from the rest of the sentence, so check it"
            results.append(Extracted(
                title=_clean_title(phrase), source_phrase=phrase, source_start=begin, source_end=end,
                requested_date=wanted, needed_skills=matched, estimated_hours=hours, explanation=explanation + ".",
            ))
    return results
