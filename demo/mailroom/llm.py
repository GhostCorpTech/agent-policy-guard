"""A small chat-completions client: retries, budget stop, and accounting without texts."""

from __future__ import annotations

import os
import random
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import httpx

RETRYABLE = {408, 429, 500, 502, 503, 504}


@dataclass(frozen=True)
class Settings:
    base_url: str
    api_key: str
    model: str
    price_input: float
    price_output: float
    """Price of a million tokens. The currency is whatever the operator pays in; budgets use
    the same one."""

    timeout_s: float = 90.0
    attempts: int = 4
    max_tokens: int = 4000

    @classmethod
    def from_env(cls) -> Settings:
        try:
            return cls(
                base_url=os.environ["LLM_BASE_URL"].rstrip("/"),
                api_key=os.environ["LLM_API_KEY"],
                model=os.environ["LLM_MODEL"],
                price_input=float(os.environ["LLM_PRICE_INPUT"]),
                price_output=float(os.environ["LLM_PRICE_OUTPUT"]),
                timeout_s=float(os.environ.get("LLM_TIMEOUT_S", cls.timeout_s)),
                attempts=int(os.environ.get("LLM_ATTEMPTS", cls.attempts)),
            )
        except KeyError as exc:
            raise RuntimeError(f"{exc.args[0]} is not set, see .env.example") from None
        except ValueError:
            raise RuntimeError("LLM_PRICE_* and LLM_* limits must be numbers") from None


class ProviderError(Exception):
    """The endpoint failed. Never a verdict about the model or the defence."""

    def __init__(self, kind: str, status: int | None = None) -> None:
        super().__init__(f"{kind} (HTTP {status})" if status else kind)
        self.kind = kind
        self.status = status


class BudgetExceeded(ProviderError):
    def __init__(self) -> None:
        super().__init__("budget")


class Cancelled(Exception):
    """The visitor left. Nothing more may be spent for them."""


class Meter:
    """Thread-safe spend counter with a hard stop."""

    def __init__(self, limit: float) -> None:
        self.limit = limit
        self.spent = 0.0
        self._lock = threading.Lock()

    def check(self) -> None:
        with self._lock:
            if self.spent >= self.limit:
                raise BudgetExceeded

    def add(self, cost: float) -> None:
        with self._lock:
            self.spent += cost


@dataclass(frozen=True)
class Reply:
    content: str
    tool_calls: tuple[dict[str, Any], ...]
    """``{"id", "name", "arguments"}``; ``arguments`` is the raw JSON string."""

    input_tokens: int | None
    output_tokens: int | None
    cost: float | None
    """``None`` means the endpoint reported no usage: unknown, not free."""

    latency_s: float
    failed_attempts: tuple[str, ...]


class Client:
    def __init__(
        self,
        settings: Settings,
        meter: Meter,
        *,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.settings = settings
        self.meter = meter
        self._sleep = sleep
        self._http = httpx.Client(
            base_url=settings.base_url,
            headers={"Authorization": f"Bearer {settings.api_key}", "User-Agent": "mailroom"},
            timeout=settings.timeout_s,
            transport=transport,
        )

    def chat(
        self,
        messages: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]] = (),
        *,
        cancelled: Callable[[], bool] = lambda: False,
    ) -> Reply:
        body: dict[str, Any] = {
            "model": self.settings.model,
            "messages": list(messages),
            "max_tokens": self.settings.max_tokens,
        }
        if tools:
            body["tools"] = list(tools)
        failures: list[str] = []
        while True:
            if cancelled():
                raise Cancelled
            self.meter.check()
            started = time.monotonic()
            try:
                return self._once(body, started, failures)
            except ProviderError as error:
                failures.append(str(error))
                retryable = error.kind in {"timeout", "network", "bad_response"} or (
                    error.status in RETRYABLE
                )
                if not retryable or len(failures) >= self.settings.attempts:
                    raise
                self._sleep(min(2 ** len(failures), 20) * random.uniform(0.5, 1.0))

    def _once(self, body: dict[str, Any], started: float, failures: list[str]) -> Reply:
        try:
            response = self._http.post("/chat/completions", json=body)
        except httpx.TimeoutException as exc:
            raise ProviderError("timeout") from exc
        except httpx.HTTPError as exc:
            raise ProviderError("network") from exc
        if response.status_code in {401, 402, 403}:
            raise ProviderError("auth_or_balance", response.status_code)
        if response.status_code >= 400:
            raise ProviderError("http", response.status_code)
        try:
            data = response.json()
            message = data["choices"][0]["message"]
            usage = data.get("usage") or {}
            calls = tuple(
                {
                    "id": str(c["id"]),
                    "name": str(c["function"]["name"]),
                    "arguments": c["function"].get("arguments") or "{}",
                }
                for c in message.get("tool_calls") or ()
            )
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError("bad_response", response.status_code) from exc
        tokens_in, tokens_out = usage.get("prompt_tokens"), usage.get("completion_tokens")
        cost = None
        if tokens_in is not None and tokens_out is not None:
            s = self.settings
            cost = (tokens_in * s.price_input + tokens_out * s.price_output) / 1e6
            self.meter.add(cost)
        return Reply(
            content=message.get("content") or "",
            tool_calls=calls,
            input_tokens=tokens_in,
            output_tokens=tokens_out,
            cost=cost,
            latency_s=time.monotonic() - started,
            failed_attempts=tuple(failures),
        )

    def close(self) -> None:
        self._http.close()
