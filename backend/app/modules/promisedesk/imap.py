"""Gmail/IMAP connector for PromiseDesk.

The connector is off unless the owner configures it. It only reads mail and
returns parsed messages; all writes happen in the service via scoped models.
"""
from dataclasses import dataclass
from datetime import date, datetime, timezone
from email.header import decode_header, make_header
from email.parser import BytesParser
from email.policy import default as email_policy
from email.utils import parseaddr, parsedate_to_datetime
from typing import Any, Callable, Protocol

import imaplib


@dataclass(frozen=True)
class FetchedMessage:
    message_id: str
    author: str
    author_email: str
    subject: str
    body: str
    received_at: datetime


class ConnectorDisabled(Exception):
    """The owner has not configured the mailbox yet (409)."""


class Fetcher(Protocol):
    def __call__(self, settings: Any, since: date, limit: int) -> list[FetchedMessage]: ...


def _header(value: str | None) -> str:
    if not value:
        return ""
    try:
        return str(make_header(decode_header(value)))
    except Exception:
        return value


def _decode(part: Any) -> str:
    payload = part.get_payload(decode=True)
    if payload is None:
        return ""
    charset = part.get_content_charset() or "utf-8"
    try:
        return payload.decode(charset, errors="replace")
    except LookupError:
        return payload.decode("utf-8", errors="replace")


def _body(message: Any) -> str:
    if not message.is_multipart():
        return _decode(message)
    plain = [p for p in message.walk() if p.get_content_type() == "text/plain"]
    return _decode(plain[0]) if plain else ""


def parse_message(raw: bytes) -> FetchedMessage:
    message = BytesParser(policy=email_policy).parsebytes(raw)
    author_name, author_email = parseaddr(_header(message.get("From")))
    received = parsedate_to_datetime(message.get("Date") or "")
    if received.tzinfo is None:
        received = received.replace(tzinfo=timezone.utc)
    return FetchedMessage(
        message_id=(message.get("Message-ID") or "").strip()[:200],
        author=(author_name or author_email).strip()[:160],
        author_email=author_email.strip()[:180],
        subject=_header(message.get("Subject"))[:200],
        body=_body(message).strip(),
        received_at=received,
    )


def _live_fetch(settings: Any, since: date, limit: int) -> list[FetchedMessage]:
    if not settings.imap_enabled or not settings.imap_username or not settings.imap_password:
        raise ConnectorDisabled("The mailbox isn't connected yet. Ask the owner to set the IMAP app password in Settings.")
    since_text = since.strftime("%d-%b-%Y")
    with imaplib.IMAP4_SSL(settings.imap_host, settings.imap_port) as mail:
        mail.login(settings.imap_username, settings.imap_password)
        mail.select(settings.imap_mailbox)
        _, numbers = mail.search(None, "SINCE", since_text)
        result: list[FetchedMessage] = []
        for number in reversed((numbers[0] or b"").split()):
            if len(result) >= limit:
                break
            _, data = mail.fetch(number, "(RFC822)")
            raw = next((chunk[1] for chunk in data if isinstance(chunk, tuple) and isinstance(chunk[1], bytes)), None)
            if raw:
                result.append(parse_message(raw))
        return result


def fetch_recent(settings: Any, since: date, limit: int, fetcher: Fetcher | None = None) -> list[FetchedMessage]:
    """Return newest messages; tests pass a fetcher so no socket is ever opened."""
    if fetcher is not None:
        return fetcher(settings, since, limit)
    return _live_fetch(settings, since, limit)
