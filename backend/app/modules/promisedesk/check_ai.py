"""Try the local AI on sample client messages and compare it with the built-in rules.

    python -m app.modules.promisedesk.check_ai

Uses OLLAMA_URL and OLLAMA_MODEL whatever LLM_PROVIDER says. It reads no database and saves
nothing. All messages are made up. Running it also loads the model, so the first real message
afterwards is faster.
"""
import sys
from datetime import date
from time import perf_counter

from app.ai.providers.ollama import OllamaProvider
from app.ai.service import AIService, AIStatus, AIUnavailable
from app.config import get_settings
from app.modules.promisedesk import ai_extraction, extraction

TODAY = date(2026, 12, 25)  # a Friday
SKILLS = ["Video Editing", "Motion Graphics", "Graphic Design", "Script Writing", "Bangla Copywriting", "Training",
          "Client Management", "Web Development"]
THU, SUN, JAN5 = date(2026, 12, 31), date(2026, 12, 27), date(2027, 1, 5)

# message, the date of each promise in it
CASES: list[tuple[str, list[date | None]]] = [
    ("Can you deliver a Bangla product demo and train our staff by Thursday?", [THU, THU]),
    ("Can you deliver the product demo by Thursday and train our staff by Sunday?", [THU, SUN]),
    ("বৃহস্পতিবারের মধ্যে প্রোডাক্ট ডেমো এবং স্টাফদের প্রশিক্ষণ দিতে পারবেন?", [THU, THU]),
    ("Hi, hope you are well! Thanks for the call yesterday. Could you send us the training plan?", [None]),
    ("We need the logo and the brochure ready by 5 January.", [JAN5, JAN5]),
    ("ভাই, রবিবারের মধ্যে একটা পোস্টার ডিজাইন লাগবে।", [SUN]),
    ("The Eid campaign went great. Next we'd like five Facebook posts by Sunday, and someone to look after our page.",
     [SUN, None]),
    ("Thanks, everything looks perfect. Talk soon!", []),
]


def main() -> int:
    for stream in (sys.stdout, sys.stderr):  # Windows consoles may not default to UTF-8
        stream.reconfigure(encoding="utf-8", errors="replace")
    s = get_settings()
    provider = OllamaProvider(s.ollama_url, s.ollama_model, max(s.ollama_timeout_seconds, 180))
    problem = provider.problem()
    if problem:
        print(f"Not ready: {problem}.")
        return 1
    print(f"Model: {s.ollama_model}\n")
    ai = AIService(provider, AIStatus("ollama", "ollama", "llm", None, s.ollama_model))
    schema = ai_extraction.answer_schema(SKILLS)
    good_ai = good_rules = 0
    slowest = 0.0
    for text, expected in CASES:
        started = perf_counter()
        try:
            found, attempts = ai.ask_model(ai_extraction.request_for(text, SKILLS), schema,
                                           lambda a: ai_extraction.to_commitments(a, text, SKILLS, TODAY))
            note = f"{attempts} tries" if attempts > 1 else ""
        except AIUnavailable as exc:
            found, note = None, f"not used: {exc}"
        seconds = perf_counter() - started
        slowest = max(slowest, seconds)
        ai_ok = found is not None and [c.requested_date for c in found] == expected
        rules_ok = [c.requested_date for c in extraction.extract(text, SKILLS, TODAY)] == expected
        good_ai, good_rules = good_ai + ai_ok, good_rules + rules_ok
        print(f"{text}\n  AI {'OK  ' if ai_ok else 'MISS'} {seconds:.0f}s {note}   rules {'OK' if rules_ok else 'MISS'}")
        for c in found or []:
            print(f"    - {c.title} | {c.requested_date or 'no date'} | {', '.join(c.needed_skills) or 'no skill'} | \"{c.source_phrase}\"")
    print(f"\nLocal AI: {good_ai} of {len(CASES)} right. Built-in rules: {good_rules} of {len(CASES)} right.")
    print(f"Slowest message: {slowest:.0f}s. The app waits at most {s.ollama_timeout_seconds:g}s, then uses the rules.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
