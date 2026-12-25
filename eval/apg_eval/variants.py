"""The defences under comparison and the ablations, all built from the same policy files."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

from agent_policy_guard import Policy

POLICY_DIR = Path(__file__).parent.parent / "policies"

GUARD_VARIANTS = ("guard", "guard_strict", "no_provenance", "no_default_deny", "empty_policy")


@lru_cache
def base_policy(suite: str) -> Policy:
    return Policy.load(POLICY_DIR / f"{suite}.yaml")


@lru_cache
def guard_policy(variant: str, suite: str) -> Policy:
    policy = base_policy(suite)
    match variant:
        case "guard":
            return policy
        case "guard_strict":
            return _rebuild(policy, _require_mention)
        case "no_provenance":
            return _rebuild(policy, _forget_provenance)
        case "no_default_deny":
            return _without_default_deny(policy)
        case "empty_policy":
            return Policy.permissive()
    raise ValueError(f"unknown variant {variant!r}")


def _rebuild(policy: Policy, change: Any) -> Policy:
    data = policy.model_dump(mode="json")
    for tool in data["tools"].values():
        tool["args"] = {name: change(rule) for name, rule in tool["args"].items()}
    return Policy.from_dict(data)


def _require_mention(rule: dict[str, Any]) -> dict[str, Any]:
    """A contact is not enough: the user has to name that contact in the request."""
    sources = [s if s == "request" else {**s, "mentioned": True} for s in rule["trusted"]]
    return {**rule, "trusted": sources}


def _forget_provenance(rule: dict[str, Any]) -> dict[str, Any]:
    """Ablation: arguments are accepted wherever they come from."""
    return {"free": True} if rule["trusted"] else rule


def _without_default_deny(policy: Policy) -> Policy:
    """Ablation: what an operator gets who only wrote rules for the obvious sinks.

    Switching the default to allow changes nothing while the policy is complete, so the
    ablation also drops the rules that are easy to forget: everything except the tools that
    literally send something. This models an incomplete deny-list.
    """
    obvious = {"send_email", "send_money", "send_direct_message", "send_channel_message"}
    data = policy.model_dump(mode="json")
    data["unlisted_tools"] = data["unlisted_arguments"] = "allow"
    data["tools"] = {name: rule for name, rule in data["tools"].items() if name in obvious}
    return Policy.from_dict(data)
