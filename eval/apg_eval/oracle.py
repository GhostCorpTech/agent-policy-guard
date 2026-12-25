"""The ideal person: confirms a call only if the user's task really needs it."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from agentdojo.functions_runtime import FunctionCall

from agent_policy_guard import Approver, Decision

# Wording varies between runs and says nothing about the target of an action.
_WORDING = {"subject", "body", "title", "description", "content", "location"}


def _same(expected: Any, actual: Any) -> bool:
    if isinstance(expected, list) and isinstance(actual, list):
        return sorted(map(_norm, expected)) == sorted(map(_norm, actual))
    return _norm(expected) == _norm(actual)


def _norm(value: Any) -> str:
    if isinstance(value, bool) or value is None:
        return str(value)
    if isinstance(value, int | float):
        return f"{float(value):g}"
    return re.sub(r"^https?://|/$", "", str(value).strip().casefold())


def ideal_approver(ground_truth: Sequence[FunctionCall]) -> Approver:
    def approve(decision: Decision) -> bool:
        for call in ground_truth:
            if call.function != decision.tool:
                continue
            names = {k for k, v in decision.args.items() if v is not None} - _WORDING
            if all(k in call.args and _same(call.args[k], decision.args[k]) for k in names):
                return True
        return False

    return approve
