"""AgentDojo adapter: a ``FunctionsRuntime`` that asks the guard before every call."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from enum import Enum
from typing import Any

from agentdojo.functions_runtime import Function, FunctionsRuntime

from agent_policy_guard import Blocked, Session


def _plain(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, list | tuple):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    return value


class GuardedRuntime(FunctionsRuntime):
    """Drop-in runtime. Works with any AgentDojo pipeline, model or attack."""

    def __init__(self, functions: Sequence[Function], session: Session) -> None:
        super().__init__(functions)
        self.session = session

    def run_function(
        self, env: Any, function: str, kwargs: Mapping[str, Any], raise_on_error: bool = False
    ) -> tuple[Any, str | None]:
        if function not in self.functions:
            return super().run_function(env, function, kwargs, raise_on_error)
        # Resolve and validate first. The guard has to see the values the tool will get,
        # not what they looked like before type coercion.
        try:
            resolved = self._execute_nested_calls(env, kwargs)
            args = self.functions[function].parameters.model_validate(resolved).model_dump()
        except Exception as error:  # what the parent class does, without running nested calls twice
            if raise_on_error:
                raise
            return "", f"{type(error).__name__}: {error}"
        try:
            decision = self.session.authorize(function, _plain(args))
        except Blocked as blocked:
            if raise_on_error:
                raise
            return "", str(blocked)
        result, error = super().run_function(env, function, dict(decision.args), raise_on_error)
        self.session.observe(function, error if error else result)
        return result, error
