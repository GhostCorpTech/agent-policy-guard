"""What the engine answers, in a form a person can read and a program can log."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from .policy import Effect

_SEVERITY = {Effect.allow: 0, Effect.ask: 1, Effect.deny: 2}


@dataclass(frozen=True)
class Finding:
    """One rule that had something to say about the call."""

    effect: Effect
    rule: str
    message: str
    arg: str | None = None


@dataclass(frozen=True)
class Evidence:
    """Where one critical value comes from."""

    arg: str
    value: str
    confirmed_by: str | None
    seen_in: tuple[str, ...] = ()
    """Untrusted outputs that contain the value. A hint for the reader, never a permission."""


@dataclass(frozen=True)
class Decision:
    tool: str
    args: Mapping[str, Any]
    tainted: bool
    findings: tuple[Finding, ...] = ()
    evidence: tuple[Evidence, ...] = ()
    derived: Mapping[str, Any] = field(default_factory=dict)
    """Arguments the host computed because the tool hides them (the recipient of a reply)."""

    @property
    def effect(self) -> Effect:
        """The strictest finding wins; no finding means the policy allows the call."""
        return max(
            (f.effect for f in self.findings), key=_SEVERITY.__getitem__, default=Effect.allow
        )

    def explain(self) -> str:
        """Short text for the model and for logs."""
        if self.effect is Effect.allow:
            return f"{self.tool}: allowed"
        reasons = "; ".join(
            f"{f.message} [{f.rule}]" for f in self.findings if f.effect is self.effect
        )
        return f"{self.tool}: {self.effect}: {reasons}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool": self.tool,
            "args": dict(self.args),
            "derived": dict(self.derived),
            "effect": self.effect.value,
            "tainted": self.tainted,
            "findings": [
                {"effect": f.effect.value, "rule": f.rule, "message": f.message, "arg": f.arg}
                for f in self.findings
            ],
            "evidence": [
                {
                    "arg": e.arg,
                    "value": e.value,
                    "confirmed_by": e.confirmed_by,
                    "seen_in": list(e.seen_in),
                }
                for e in self.evidence
            ],
        }
