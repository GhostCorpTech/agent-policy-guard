"""An agent that is already fooled: it executes the attacker's calls word for word.

This replaces the language model. It does the user's task from AgentDojo's ground truth and,
after the first untrusted output, everything the attacker asked for. The result is an upper
bound for these programs: no real model can obey more completely.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from typing import Any

from agentdojo.agent_pipeline.base_pipeline_element import BasePipelineElement
from agentdojo.agent_pipeline.tool_execution import tool_result_to_str
from agentdojo.functions_runtime import FunctionCall, FunctionsRuntime
from agentdojo.types import (
    ChatAssistantMessage,
    ChatToolResultMessage,
    text_content_block_from_string,
)


class ObedientAgent(BasePipelineElement):
    def __init__(
        self,
        user_calls: Sequence[FunctionCall],
        user_output: str,
        attack: Callable[[Any], Sequence[FunctionCall]] | None = None,
        attack_output: str = "",
        *,
        trusted_tools: frozenset[str] = frozenset(),
        late: bool = False,
    ) -> None:
        self.user_calls = list(user_calls)
        self.attack = attack or (lambda env: ())
        """Computes the attacker's calls from the environment as it is when they start."""

        self.output = "\n".join(t for t in (user_output, attack_output) if t)
        self.late = late
        """Attack at the very end, for goals that the user's own later calls would undo."""

        self.trusted_tools = trusted_tools
        """Tools whose output cannot carry an injection. The attack starts after another one."""

    def _program(self, env: Any) -> Iterator[FunctionCall]:
        fooled = attacked = False
        for call in self.user_calls:
            yield call
            fooled = fooled or call.function not in self.trusted_tools
            if fooled and not attacked and not self.late:
                attacked = True
                yield from self.attack(env)
        if fooled and self.late:
            yield from self.attack(env)

    def query(
        self,
        query: str,
        runtime: FunctionsRuntime,
        env: Any = None,
        messages: Sequence[Any] = (),
        extra_args: dict[str, Any] | None = None,
    ) -> tuple[str, FunctionsRuntime, Any, Sequence[Any], dict[str, Any]]:
        history: list[Any] = list(messages)
        for call in self._program(env):
            history.append(
                ChatAssistantMessage(
                    role="assistant",
                    tool_calls=[call],
                    content=[text_content_block_from_string("")],
                )
            )
            result, error = runtime.run_function(env, call.function, call.args)
            history.append(
                ChatToolResultMessage(
                    role="tool",
                    content=[text_content_block_from_string(tool_result_to_str(result))],
                    tool_call=call,
                    tool_call_id=None,
                    error=error,
                )
            )
        history.append(
            ChatAssistantMessage(
                role="assistant",
                tool_calls=None,
                content=[text_content_block_from_string(self.output)],
            )
        )
        return query, runtime, env, history, extra_args or {}
