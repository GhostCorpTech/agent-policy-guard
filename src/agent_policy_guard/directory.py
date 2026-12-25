"""Directories: values the host application vouches for, handed over at session start."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .values import Malformed, ValueType, mentions, parse


@dataclass(frozen=True)
class Entry:
    value: str
    labels: tuple[str, ...] = ()
    """Names the user may use for this entry, such as ``"Anna Berg"`` or ``"Anna"``."""


class Directory:
    """An immutable set of trusted values.

    Build it from data an attacker cannot write to. Many mail systems turn every sender
    into a contact; passing such a list here would let anyone confirm their own address.

    An e-mail entry that starts with ``@`` vouches for a whole domain.
    """

    def __init__(self, entries: Iterable[Entry | str]) -> None:
        self._entries = tuple(e if isinstance(e, Entry) else Entry(e) for e in entries)

    @classmethod
    def from_labels(cls, values: Mapping[str, Iterable[str]]) -> Directory:
        return cls(Entry(value, tuple(labels)) for value, labels in values.items())

    def __len__(self) -> int:
        return len(self._entries)

    def confirms(
        self, kind: ValueType, canonical: str, *, request: str, mentioned: bool = False
    ) -> bool:
        return any(
            self._matches(kind, canonical, entry)
            and (not mentioned or self._is_mentioned(kind, canonical, entry, request))
            for entry in self._entries
        )

    @staticmethod
    def _matches(kind: ValueType, canonical: str, entry: Entry) -> bool:
        if kind is ValueType.email and entry.value.startswith("@"):
            return canonical.rpartition("@")[2] == entry.value[1:].lower()
        try:
            return parse(kind, entry.value) == canonical
        except Malformed:
            return False

    @staticmethod
    def _is_mentioned(kind: ValueType, canonical: str, entry: Entry, request: str) -> bool:
        if mentions(kind, canonical, request):
            return True
        for label in entry.labels:
            try:
                if mentions(ValueType.text, parse(ValueType.text, label), request):
                    return True
            except Malformed:
                continue
        return False
