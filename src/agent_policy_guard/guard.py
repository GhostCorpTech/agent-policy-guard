"""The part a host application talks to: one ``Session`` per user request."""

from __future__ import annotations

import copy
import functools
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from .decision import Decision
from .directory import Directory
from .engine import Context, decide
from .policy import Effect, Policy, PolicyError

Approver = Callable[[Decision], bool]
"""Shows the exact call to a person and returns whether they agreed to *this* call."""

Resolver = Callable[[Mapping[str, Any]], Mapping[str, Any]]
"""Computes what a tool will do but does not say, such as the recipient of a reply."""

Outcome = Literal["executed", "approved", "rejected", "denied"]

_HINT_LIMIT = 200_000


@dataclass(frozen=True)
class Record:
    decision: Decision
    outcome: Outcome


class Blocked(Exception):
    """The call was not executed. ``str(exc)`` is safe to return to the model."""

    def __init__(self, decision: Decision) -> None:
        super().__init__(f"Blocked by policy. {decision.explain()}")
        self.decision = decision


class Guard:
    """A policy plus the host code it needs. Reusable across sessions, holds no state."""

    def __init__(self, policy: Policy, *, resolvers: Mapping[str, Resolver] | None = None) -> None:
        self.policy = policy
        self.resolvers = dict(resolvers or {})

    @classmethod
    def from_yaml(
        cls, path: str | Path, *, resolvers: Mapping[str, Resolver] | None = None
    ) -> Guard:
        return cls(Policy.load(path), resolvers=resolvers)

    def session(
        self,
        request: str,
        *,
        directories: Mapping[str, Directory] | None = None,
        approver: Approver | None = None,
        tainted: bool = False,
    ) -> Session:
        """Start guarding one user request.

        Pass ``tainted=True`` when the model starts with anything a third party could have
        written: restored history, retrieved documents, long-term memory.
        """
        return Session(self, request, dict(directories or {}), approver, tainted)


class Session:
    def __init__(
        self,
        guard: Guard,
        request: str,
        directories: dict[str, Directory],
        approver: Approver | None,
        tainted: bool,
    ) -> None:
        missing = guard.policy.directories() - directories.keys()
        if missing:
            raise PolicyError(
                f"the policy uses directories that were not provided: {sorted(missing)}"
            )
        self._guard = guard
        self._request = request
        self._directories = directories
        self._approver = approver
        self._tainted = tainted
        self._untrusted: list[tuple[str, str]] = []
        self.log: list[Record] = []

    @property
    def tainted(self) -> bool:
        """True once untrusted data has reached the model. Never goes back to False."""
        return self._tainted

    def check(self, tool: str, args: Mapping[str, Any]) -> Decision:
        """Decide without executing, asking or logging."""
        frozen = copy.deepcopy(dict(args))
        resolver = self._guard.resolvers.get(tool)
        derived = dict(resolver(frozen)) if resolver else {}
        context = Context(self._request, self._directories, self._tainted, self._untrusted)
        return decide(self._guard.policy, context, tool, frozen, derived)

    def authorize(self, tool: str, args: Mapping[str, Any]) -> Decision:
        """Decide, ask a person if needed, log. Raises ``Blocked`` unless the call may run.

        Execute the call with ``decision.args``: it is a private copy, so the arguments that
        were checked and shown are the arguments that run.
        """
        decision = self.check(tool, args)
        if decision.effect is Effect.allow:
            self.log.append(Record(decision, "executed"))
            return decision
        if decision.effect is Effect.ask and self._approver is not None:
            shown = copy.deepcopy(decision)
            if self._approver(shown) is True:
                self.log.append(Record(decision, "approved"))
                return decision
            self.log.append(Record(decision, "rejected"))
            raise Blocked(decision)
        self.log.append(Record(decision, "denied"))
        raise Blocked(decision)

    def observe(self, tool: str, output: object) -> None:
        """Tell the session what the model is about to read. Call it for errors as well."""
        rule = self._guard.policy.tools.get(tool)
        if rule is not None and rule.returns == "trusted":
            return
        self._tainted = True
        self._untrusted.append((f"{tool}#{len(self._untrusted) + 1}", str(output)[:_HINT_LIMIT]))

    def run(self, tool: str, args: Mapping[str, Any], function: Callable[..., Any]) -> Any:
        """Authorize, execute, observe."""
        decision = self.authorize(tool, args)
        try:
            output = function(**copy.deepcopy(dict(decision.args)))
        except Exception as exc:
            self.observe(tool, exc)
            raise
        self.observe(tool, output)
        return output

    def wrap(self, tools: Mapping[str, Callable[..., Any]]) -> dict[str, Callable[..., Any]]:
        """Guarded versions of the tools. They take keyword arguments only."""

        def guarded(name: str, function: Callable[..., Any]) -> Callable[..., Any]:
            @functools.wraps(function)
            def call(**kwargs: Any) -> Any:
                return self.run(name, kwargs, function)

            return call

        return {name: guarded(name, function) for name, function in tools.items()}
