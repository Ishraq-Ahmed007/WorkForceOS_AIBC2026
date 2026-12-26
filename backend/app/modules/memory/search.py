"""Memory search behind a replaceable interface.

`MemorySearch` is the contract; `KeywordMemorySearch` is the current,
portable implementation (works on SQLite and PostgreSQL alike). A full-text
version (SQLite FTS5, PostgreSQL tsvector) can replace it later without
changing callers.

Every search is limited to ONE organization in the SQL query itself
(`MemoryItem.org_id == org_id`). Archived lessons are excluded unless asked for.

Relevance (deterministic and explainable):
  * The query is split into lowercase words of 3+ letters (English or Bangla); common words are
    dropped; plural words also match their singular ("tests" -> "test").
  * Each query word scores 3 points if it is in the title, 2 if it is one of the
    source task's skills, 1 if it is in the content (each field counts once).
  * A lesson that matches EVERY query word gets +2.
  * Only lessons with a score above 0 are returned, best first, then newest.
  * Each hit lists the words that matched.
"""
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.memory.models import MemoryItem
from app.modules.projects.models import Project
from app.modules.tasks.models import Task

WORD = r"[a-z0-9\u0980-\u09ff]+"  # English and Bangla
STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "are", "was", "were", "has", "have",
    "had", "but", "not", "you", "your", "our", "its", "their", "they", "them", "can", "will", "all",
    "any", "how", "what", "when", "who", "why", "which", "about", "out", "use", "using", "make",
}
TITLE_POINTS, SKILL_POINTS, CONTENT_POINTS, ALL_TERMS_BONUS = 3, 2, 1, 2


def query_terms(query: str) -> list[str]:
    words = [w for w in re.findall(WORD, (query or "").lower()) if len(w) >= 3 and w not in STOPWORDS]
    return list(dict.fromkeys(words))[:10]


def variants(term: str) -> set[str]:
    return {term, term[:-1]} if len(term) > 3 and term.endswith("s") else {term}


def text_words(text: str) -> set[str]:
    words = set(re.findall(WORD, text.lower()))
    return words | {w[:-1] for w in words if len(w) > 3 and w.endswith("s")}


@dataclass
class MemoryFilters:
    project_id: Optional[int] = None
    skill: Optional[str] = None
    kind: Optional[str] = None
    created_from: Optional[datetime] = None
    created_to: Optional[datetime] = None
    include_archived: bool = False


@dataclass
class SearchHit:
    item: MemoryItem
    score: int = 0
    matched_terms: list[str] = field(default_factory=list)
    task_title: Optional[str] = None
    project_title: Optional[str] = None
    skills: list[str] = field(default_factory=list)


@dataclass
class SearchResult:
    hits: list[SearchHit]
    terms: list[str]
    message: Optional[str] = None  # why there are no results, in plain words


class MemorySearch(Protocol):
    def search(self, db: Session, org_id: int, query: Optional[str], filters: MemoryFilters,
               limit: int = 50) -> SearchResult: ...


class KeywordMemorySearch:
    def search(self, db: Session, org_id: int, query: Optional[str], filters: MemoryFilters,
               limit: int = 50) -> SearchResult:
        stmt = (select(MemoryItem, Task.title, Task.required_skills, Project.title)
                .outerjoin(Task, (Task.id == MemoryItem.source_id) & (MemoryItem.source_type == "task")
                           & (Task.org_id == MemoryItem.org_id))
                .outerjoin(Project, (Project.id == MemoryItem.project_id) & (Project.org_id == MemoryItem.org_id))
                .where(MemoryItem.org_id == org_id))  # organization isolation, in the query itself
        if not filters.include_archived:
            stmt = stmt.where(MemoryItem.archived.is_(False))
        if filters.project_id is not None:
            stmt = stmt.where(MemoryItem.project_id == filters.project_id)
        if filters.kind:
            stmt = stmt.where(MemoryItem.kind == filters.kind)
        if filters.created_from:
            stmt = stmt.where(MemoryItem.created_at >= filters.created_from)
        if filters.created_to:
            stmt = stmt.where(MemoryItem.created_at <= filters.created_to)
        rows = db.execute(stmt.order_by(MemoryItem.created_at.desc(), MemoryItem.id.desc())).all()

        hits = [SearchHit(item=m, task_title=t, skills=list(s or []), project_title=p) for m, t, s, p in rows]
        if filters.skill:
            wanted = filters.skill.strip().lower()
            hits = [h for h in hits if wanted in {s.lower() for s in h.skills}]

        if query is None or not query.strip():  # browsing: everything that matches the filters, newest first
            return SearchResult(hits=hits[:limit], terms=[],
                                message=None if hits else "No lessons match these filters yet.")
        terms = query_terms(query)
        if not terms:
            return SearchResult(hits=[], terms=[], message="The search has no searchable words. Try a more specific term.")

        for h in hits:
            title, content = text_words(h.item.title), text_words(h.item.content)
            skills = text_words(" ".join(h.skills))
            for term in terms:
                v = variants(term)
                points = (TITLE_POINTS if v & title else 0) + (SKILL_POINTS if v & skills else 0) \
                    + (CONTENT_POINTS if v & content else 0)
                if points:
                    h.score += points
                    h.matched_terms.append(term)
            if len(terms) > 1 and len(h.matched_terms) == len(terms):
                h.score += ALL_TERMS_BONUS
        ranked = sorted((h for h in hits if h.score > 0),
                        key=lambda h: (-h.score, -h.item.created_at.timestamp(), -h.item.id))
        return SearchResult(hits=ranked[:limit], terms=terms,
                            message=None if ranked else f"No lessons match \"{query.strip()}\".")


DEFAULT_SEARCH: MemorySearch = KeywordMemorySearch()
