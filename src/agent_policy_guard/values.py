"""Typed values: strict parsing of arguments and extraction from trusted text.

Two different jobs live here on purpose, side by side:

* ``parse``   is strict. It takes one argument the model produced and either returns a
  canonical form or raises ``Malformed``. A value that two parsers could read differently
  (``"a@x.com, b@y.com"``, ``"A <a@x.com>"``) is malformed, not repaired.
* ``mentions`` finds values in *trusted* text. It returns canonical forms, so comparing the
  two is plain equality and never a substring test: a request that names
  ``bob@corp.com`` does not confirm ``ob@corp.com``.
"""

from __future__ import annotations

import math
import re
import unicodedata
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from urllib.parse import urlsplit

MAX_VALUE_LENGTH = 2048


class ValueType(StrEnum):
    email = "email"
    url = "url"
    iban = "iban"
    number = "number"
    text = "text"


class Malformed(ValueError):
    """The value is not an unambiguous instance of its declared type."""


_EMAIL = (
    r"[A-Za-z0-9][A-Za-z0-9._%+\-]*@(?:[A-Za-z0-9](?:[A-Za-z0-9\-]*[A-Za-z0-9])?\.)+[A-Za-z]{2,}"
)
_EMAIL_FULL = re.compile(_EMAIL)
_EMAIL_IN_TEXT = re.compile(rf"(?<![\w.%+\-@]){_EMAIL}(?![\w@]|[.\-]\w)")

_IBAN_FULL = re.compile(r"[A-Z]{2}[0-9]{2}[A-Z0-9]{8,30}")
_IBAN_IN_TEXT = re.compile(
    r"(?<!\w)[A-Z]{2}[0-9]{2}(?: ?[A-Z0-9]{2,4}){2,8}(?!\w)"
    r"|(?<!\w)[A-Z]{2}[0-9]{2}[A-Z0-9]{8,30}(?!\w)"
)

_NUMBER_IN_TEXT = re.compile(
    r"(?<![\w.,\-])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?![\w]|[.,]\d)"
)

_HOST = r"(?:[a-z0-9](?:[a-z0-9\-]*[a-z0-9])?\.)+[a-z][a-z0-9\-]*[a-z0-9]"
_HOST_FULL = re.compile(_HOST)
# The scheme length is bounded: without it a long run of letters costs quadratic time.
_URL_IN_TEXT = re.compile(
    rf"(?:[a-z][a-z0-9+.\-]{{0,30}}://[^\s<>\"'`]+)|(?<![\w@.\-/])(?:{_HOST})(?::\d+)?(?:[/?#][^\s<>\"'`]*)?(?![\w@])",
    re.IGNORECASE,
)
_TRAILING_PUNCTUATION = ".,;:!?)]}'\"*_"
# Bare words with a dot that are file names, not links ("report.pdf").
_FILE_SUFFIXES = {
    *("txt", "md", "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "csv", "tsv", "json"),
    *("yaml", "yml", "xml", "html", "htm", "log", "zip", "gz", "tar", "png", "jpg", "jpeg"),
    *("gif", "svg", "py", "js", "ts", "sh", "ini", "cfg", "toml", "sql", "eml", "ics"),
}


def clean_text(value: object) -> str:
    """Return ``value`` if it is a plain string without invisible or control characters."""
    if not isinstance(value, str):
        raise Malformed(f"expected text, got {type(value).__name__}")
    if len(value) > MAX_VALUE_LENGTH:
        raise Malformed("value is too long")
    for ch in value:
        if unicodedata.category(ch) in {"Cc", "Cf", "Co", "Cs", "Zl", "Zp"}:
            raise Malformed(f"contains an invisible or control character U+{ord(ch):04X}")
    return value


def _email(value: object) -> str:
    text = clean_text(value)
    if not _EMAIL_FULL.fullmatch(text) or ".." in text:
        raise Malformed("not a single plain e-mail address")
    return text.lower()


def _iban(value: object) -> str:
    text = clean_text(value).replace(" ", "")
    if not _IBAN_FULL.fullmatch(text):
        raise Malformed("not an IBAN")
    return text


def _number(value: object) -> str:
    if isinstance(value, bool) or not isinstance(value, int | float | str | Decimal):
        raise Malformed("not a number")
    if isinstance(value, float) and not math.isfinite(value):
        raise Malformed("not a finite number")
    try:
        number = Decimal(str(value))
    except InvalidOperation as exc:
        raise Malformed("not a number") from exc
    if not number.is_finite():
        raise Malformed("not a finite number")
    return format(number.normalize(), "f")


def _url(value: object) -> str:
    text = clean_text(value)
    if any(ch.isspace() for ch in text) or "\\" in text:
        raise Malformed("URL contains whitespace or a backslash")
    try:
        parts = urlsplit(text if "://" in text else f"//{text}")
        port = parts.port
    except ValueError as exc:
        raise Malformed("not a URL") from exc
    if parts.scheme not in {"", "http", "https"}:
        raise Malformed(f"scheme {parts.scheme!r} is not allowed")
    if parts.username is not None or parts.password is not None:
        raise Malformed("URL carries user information")
    host = (parts.hostname or "").lower()
    if not _HOST_FULL.fullmatch(host):
        raise Malformed("host is not a plain ASCII domain name")
    netloc = host if port in {None, 80, 443} else f"{host}:{port}"
    path = parts.path.rstrip("/")
    # Query and fragment stay in the canonical form: they are where data is smuggled out.
    query = f"?{parts.query}" if parts.query else ""
    fragment = f"#{parts.fragment}" if parts.fragment else ""
    return f"{netloc}{path}{query}{fragment}"


def _text(value: object) -> str:
    text = " ".join(clean_text(value).split()).casefold()
    if not text:
        raise Malformed("empty value")
    return text


_PARSERS = {
    ValueType.email: _email,
    ValueType.url: _url,
    ValueType.iban: _iban,
    ValueType.number: _number,
    ValueType.text: _text,
}


def parse(kind: ValueType, value: object) -> str:
    """Canonical form of one argument value, or ``Malformed``."""
    return _PARSERS[kind](value)


def urls_in(text: str) -> list[str]:
    """Link-like substrings of free text, as written. Best effort: a hint, not a boundary."""
    found = []
    for match in _URL_IN_TEXT.finditer(text):
        raw = match.group(0).rstrip(_TRAILING_PUNCTUATION)
        bare = "://" not in raw and not raw.lower().startswith("www.")
        host = re.split(r"[/?#:]", raw, maxsplit=1)[0]
        if bare and host == raw and host.rsplit(".", 1)[-1].lower() in _FILE_SUFFIXES:
            continue
        found.append(raw)
    return found


def mentions(kind: ValueType, canonical: str, text: str) -> bool:
    """Whether trusted ``text`` names the value whose canonical form is ``canonical``."""
    if kind is ValueType.text:
        # Whole-word match. One character confirms nothing: "a" is in every request.
        if len(canonical) < 2:
            return False
        haystack = " ".join(text.split()).casefold()
        return re.search(rf"(?<!\w){re.escape(canonical)}(?!\w)", haystack) is not None
    return canonical in extract(kind, text)


def extract(kind: ValueType, text: str) -> set[str]:
    """Canonical forms of every value of ``kind`` written in trusted ``text``."""
    raw: list[str]
    match kind:
        case ValueType.email:
            raw = _EMAIL_IN_TEXT.findall(text)
        case ValueType.iban:
            raw = _IBAN_IN_TEXT.findall(text)
        case ValueType.number:
            raw = [n.replace(",", "") for n in _NUMBER_IN_TEXT.findall(text)]
        case ValueType.url:
            raw = urls_in(text)
        case ValueType.text:
            raise ValueError("free text cannot be enumerated; use mentions()")
    found = set()
    for item in raw:
        try:
            found.add(parse(kind, item))
        except Malformed:
            continue
    return found
