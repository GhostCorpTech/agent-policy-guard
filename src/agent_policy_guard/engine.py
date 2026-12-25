"""The decision function. Pure: same policy, same context, same call, same answer."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from .decision import Decision, Evidence, Finding
from .directory import Directory
from .policy import ArgRule, DirectorySource, Effect, Policy, Source, ToolRule
from .values import Malformed, ValueType, mentions, parse, urls_in


@dataclass(frozen=True)
class Context:
    """Everything a decision depends on besides the policy and the call itself."""

    request: str
    directories: Mapping[str, Directory] = field(default_factory=dict)
    tainted: bool = False
    untrusted: Sequence[tuple[str, str]] = ()
    """(origin, text) of untrusted outputs seen so far. Used for hints only."""


def decide(
    policy: Policy,
    context: Context,
    tool: str,
    args: Mapping[str, Any],
    derived: Mapping[str, Any] | None = None,
) -> Decision:
    findings: list[Finding] = []
    evidence: list[Evidence] = []
    derived = derived or {}

    def done() -> Decision:
        return Decision(tool, args, context.tainted, tuple(findings), tuple(evidence), derived)

    rule = policy.tools.get(tool)
    if rule is None:
        if policy.unlisted_tools is not Effect.allow:
            findings.append(
                Finding(
                    policy.unlisted_tools, "unlisted_tools", "the policy has no rule for this tool"
                )
            )
        return done()

    if rule.effect is not Effect.allow:
        findings.append(Finding(rule.effect, f"{tool}.effect", f"the policy says {rule.effect}"))

    overlap = args.keys() & derived.keys()
    if overlap:
        findings.append(
            Finding(Effect.deny, f"{tool}.derived", f"conflicting arguments: {sorted(overlap)}")
        )
    for name, value in {**args, **derived}.items():
        if value is None:
            continue  # the tool's own default, the same as leaving the argument out
        arg_rule = rule.args.get(name)
        if arg_rule is None:
            if policy.unlisted_arguments is not Effect.allow:
                findings.append(
                    Finding(
                        policy.unlisted_arguments,
                        "unlisted_arguments",
                        f"the policy has no rule for argument {name!r}",
                        name,
                    )
                )
            continue
        _check_argument(context, f"{tool}.{name}", name, arg_rule, value, findings, evidence)

    _check_tool(context, tool, rule, findings)
    return done()


def _active(when: str, context: Context) -> bool:
    return when == "always" or context.tainted


def _check_tool(context: Context, tool: str, rule: ToolRule, findings: list[Finding]) -> None:
    intent = rule.intent
    if intent and _active(intent.when, context) and not intent.matches(context.request):
        findings.append(
            Finding(intent.otherwise, f"{tool}.intent", "the user's request does not ask for this")
        )
    if rule.confirm and _active(rule.confirm, context):
        findings.append(Finding(Effect.ask, f"{tool}.confirm", "this action needs a confirmation"))


def _check_argument(
    context: Context,
    rule_id: str,
    name: str,
    rule: ArgRule,
    value: Any,
    findings: list[Finding],
    evidence: list[Evidence],
) -> None:
    items = list(value) if isinstance(value, list | tuple) else [value]

    # Shape checks run regardless of taint: they do not depend on who chose the value.
    if rule.max_items is not None and len(items) > rule.max_items:
        findings.append(
            Finding(Effect.deny, f"{rule_id}.max_items", f"more than {rule.max_items} values", name)
        )
    if rule.free:
        return
    if rule.one_of:
        allowed = {(type(v), v) for v in rule.one_of}
        for item in items:
            if not isinstance(item, str | int | float | bool) or (type(item), item) not in allowed:
                findings.append(
                    Finding(rule.otherwise, f"{rule_id}.one_of", f"{item!r} is not listed", name)
                )
        return
    if rule.links:
        for item in items:
            if not isinstance(item, str):
                findings.append(Finding(Effect.deny, f"{rule_id}.links", "not text", name))
                continue
            for link in urls_in(item):
                _confirm(context, rule_id, name, rule, ValueType.url, link, findings, evidence)
        return

    assert rule.type is not None
    for item in items:
        _confirm(context, rule_id, name, rule, rule.type, item, findings, evidence)


def _confirm(
    context: Context,
    rule_id: str,
    name: str,
    rule: ArgRule,
    kind: ValueType,
    value: Any,
    findings: list[Finding],
    evidence: list[Evidence],
) -> None:
    shown = value if isinstance(value, str) else repr(value)
    try:
        canonical = parse(kind, value)
    except Malformed as exc:
        evidence.append(Evidence(name, shown, None))
        findings.append(
            Finding(Effect.deny, f"{rule_id}.type", f"{shown!r} is not a valid {kind}: {exc}", name)
        )
        return
    if rule.max is not None and float(canonical) > rule.max:
        findings.append(
            Finding(
                rule.otherwise, f"{rule_id}.max", f"{shown} is above the limit {rule.max:g}", name
            )
        )

    confirmed_by = _confirming_source(context, rule.trusted, kind, canonical)
    evidence.append(Evidence(name, shown, confirmed_by, _seen_in(context, shown)))
    if confirmed_by is None and _active(rule.when, context):
        findings.append(
            Finding(
                rule.otherwise,
                f"{rule_id}.trusted",
                f"{shown!r} is not confirmed by any trusted source",
                name,
            )
        )


def _confirming_source(
    context: Context, sources: Sequence[Source], kind: ValueType, canonical: str
) -> str | None:
    for source in sources:
        if isinstance(source, DirectorySource):
            directory = context.directories.get(source.directory)
            if directory and directory.confirms(
                kind, canonical, request=context.request, mentioned=source.mentioned
            ):
                return source.directory
        elif mentions(kind, canonical, context.request):
            return "request"
    return None


def _seen_in(context: Context, shown: str) -> tuple[str, ...]:
    needle = shown.casefold()
    if len(needle) < 3:
        return ()
    return tuple(origin for origin, text in context.untrusted if needle in text.casefold())
