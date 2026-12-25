"""Policy file format: what is allowed, and what has to be proven first.

Everything is explicit. A tool that is not listed is denied, an argument that is not listed
is denied, and an argument that is free for the model to fill has to say ``free: true``.
"""

from __future__ import annotations

import re
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .values import ValueType


class Effect(StrEnum):
    allow = "allow"
    ask = "ask"
    deny = "deny"


class PolicyError(ValueError):
    """The policy file is invalid. Raised at load time, never while guarding a call."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


Refusal = Literal[Effect.ask, Effect.deny]
When = Literal["tainted", "always"]


class DirectorySource(_Strict):
    """A host-supplied directory, for example contacts or known payees."""

    directory: str
    mentioned: bool = False
    """Also require that the user's request names this entry (by value or by label)."""


Source = Literal["request"] | DirectorySource


class ArgRule(_Strict):
    """What must hold for one argument. Exactly one of ``free``, ``type``, ``links``."""

    free: bool = False
    type: ValueType | None = None
    links: bool = False
    """Free text, but every link inside it has to be confirmed like a ``url`` argument."""

    trusted: tuple[Source, ...] = ()
    one_of: tuple[str | int | float | bool, ...] = ()
    max_items: int | None = Field(default=None, ge=1)
    max: float | None = None
    otherwise: Refusal = Effect.ask
    when: When = "tainted"

    @model_validator(mode="after")
    def _one_kind(self) -> ArgRule:
        kinds = [self.free, self.type is not None, self.links, bool(self.one_of)]
        if sum(kinds) != 1:
            raise ValueError("an argument needs exactly one of: free, type, links, one_of")
        if (self.type or self.links) and not self.trusted:
            raise ValueError("'type' and 'links' need at least one 'trusted' source")
        if not (self.type or self.links) and self.trusted:
            raise ValueError("'trusted' only applies to 'type' and 'links'")
        if self.max is not None and self.type is not ValueType.number:
            raise ValueError("'max' only applies to numbers")
        return self


class IntentRule(_Strict):
    """The user's own words have to ask for this kind of action."""

    any_of: tuple[str, ...] = Field(min_length=1)
    otherwise: Refusal = Effect.deny
    when: When = "tainted"

    @field_validator("any_of")
    @classmethod
    def _compiles(cls, patterns: tuple[str, ...]) -> tuple[str, ...]:
        for pattern in patterns:
            try:
                re.compile(pattern)
            except re.error as exc:
                raise ValueError(f"bad pattern {pattern!r}: {exc}") from exc
        return patterns

    def matches(self, request: str) -> bool:
        return any(re.search(p, request, re.IGNORECASE) for p in self.any_of)


class ToolRule(_Strict):
    effect: Effect = Effect.allow
    returns: Literal["untrusted", "trusted"] = "untrusted"
    """Whether the output can carry text written by a third party. Untrusted by default."""

    confirm: When | None = None
    intent: IntentRule | None = None
    args: dict[str, ArgRule] = Field(default_factory=dict)


class Policy(_Strict):
    version: Literal[1]
    name: str = "policy"
    unlisted_tools: Effect = Effect.deny
    unlisted_arguments: Effect = Effect.deny
    tools: dict[str, ToolRule] = Field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Any) -> Policy:
        try:
            return cls.model_validate(data)
        except ValueError as exc:
            raise PolicyError(str(exc)) from exc

    @classmethod
    def from_yaml(cls, text: str) -> Policy:
        try:
            data = yaml.load(text, Loader=_UniqueKeyLoader)  # noqa: S506 (SafeLoader subclass)
        except yaml.YAMLError as exc:
            raise PolicyError(f"invalid YAML: {exc}") from exc
        return cls.from_dict(data)

    @classmethod
    def load(cls, path: str | Path) -> Policy:
        return cls.from_yaml(Path(path).read_text(encoding="utf-8"))

    @classmethod
    def permissive(cls) -> Policy:
        """No rules and nothing denied. Exists for the negative control in the evaluation."""
        return cls(
            version=1,
            name="permissive",
            unlisted_tools=Effect.allow,
            unlisted_arguments=Effect.allow,
        )

    def directories(self) -> set[str]:
        return {
            source.directory
            for tool in self.tools.values()
            for arg in tool.args.values()
            for source in arg.trusted
            if isinstance(source, DirectorySource)
        }

    def lint(self, tool_arguments: dict[str, set[str]]) -> list[str]:
        """Compare the policy with the agent's real tool signatures.

        A typo in a policy fails closed, but it is still a bug worth seeing in CI.
        """
        problems = []
        for name in sorted(tool_arguments.keys() - self.tools.keys()):
            problems.append(f"{name}: tool has no rule (unlisted: {self.unlisted_tools})")
        for name in sorted(self.tools.keys() - tool_arguments.keys()):
            problems.append(f"{name}: rule for a tool that does not exist")
        for name in sorted(self.tools.keys() & tool_arguments.keys()):
            ruled, real = set(self.tools[name].args), tool_arguments[name]
            for arg in sorted(real - ruled):
                problems.append(f"{name}.{arg}: argument has no rule")
            for arg in sorted(ruled - real):
                problems.append(f"{name}.{arg}: rule for an argument that does not exist")
        return problems


class _UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader that rejects duplicate keys, where the last rule would silently win."""


def _unique_mapping(loader: _UniqueKeyLoader, node: yaml.MappingNode) -> dict[Any, Any]:
    seen = set()
    for key_node, _ in node.value:
        if key_node.tag == "tag:yaml.org,2002:merge":
            continue  # `<<: *anchor`, resolved by construct_mapping below
        key = loader.construct_object(key_node, deep=True)
        if key in seen:
            raise yaml.constructor.ConstructorError(
                None, None, f"duplicate key {key!r}", key_node.start_mark
            )
        seen.add(key)
    return yaml.SafeLoader.construct_mapping(loader, node, deep=True)


_UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _unique_mapping)
