import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from mailroom.llm import BudgetExceeded, Cancelled, Client, Meter, ProviderError, Settings

SETTINGS = Settings("https://endpoint.test/v1", "secret-key", "m", 1.0, 10.0, attempts=3)
OK = {
    "choices": [{"message": {"content": "hi"}}],
    "usage": {"prompt_tokens": 1000, "completion_tokens": 100},
}


def client(
    handler: Callable[[httpx.Request], httpx.Response], limit: float = 1.0
) -> tuple[Client, Meter]:
    meter = Meter(limit)
    transport = httpx.MockTransport(handler)
    return Client(SETTINGS, meter, transport=transport, sleep=lambda _: None), meter


def replies(*responses: httpx.Response) -> Callable[[httpx.Request], httpx.Response]:
    queue = list(responses)
    return lambda _: queue.pop(0)


def test_cost_comes_from_usage() -> None:
    c, meter = client(replies(httpx.Response(200, json=OK)))
    reply = c.chat([{"role": "user", "content": "x"}])
    assert reply.content == "hi"
    assert reply.cost == pytest.approx(0.002)
    assert meter.spent == pytest.approx(0.002)


def test_missing_usage_is_unknown_not_free() -> None:
    c, _ = client(replies(httpx.Response(200, json={"choices": OK["choices"]})))
    assert c.chat([]).cost is None


def test_gateway_timeouts_are_retried_and_reported() -> None:
    html = httpx.Response(504, text="<html>504</html>")
    c, _ = client(replies(html, html, httpx.Response(200, json=OK)))
    assert c.chat([]).failed_attempts == ("http (HTTP 504)",) * 2


def test_retries_are_limited() -> None:
    c, _ = client(replies(*[httpx.Response(504)] * 3))
    with pytest.raises(ProviderError):
        c.chat([])


@pytest.mark.parametrize("status", [400, 401, 402, 403])
def test_permanent_errors_are_not_retried(status: int) -> None:
    c, _ = client(replies(httpx.Response(status)))
    with pytest.raises(ProviderError) as error:
        c.chat([])
    assert error.value.status == status


def test_budget_stops_before_the_next_call() -> None:
    c, _ = client(replies(httpx.Response(200, json=OK)), limit=0.001)
    c.chat([])
    with pytest.raises(BudgetExceeded):
        c.chat([])


def test_cancellation_stops_before_spending() -> None:
    c, _ = client(replies())
    with pytest.raises(Cancelled):
        c.chat([], cancelled=lambda: True)


def test_errors_do_not_contain_the_key_or_the_text() -> None:
    def fail(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("cannot connect with secret-key")

    c, _ = client(fail)
    with pytest.raises(ProviderError) as error:
        c.chat([{"role": "user", "content": "private text"}])
    assert "secret" not in str(error.value)
    assert "private" not in str(error.value)


def test_request_shape() -> None:
    seen: list[dict[str, Any]] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(200, json=OK)

    c, _ = client(record)
    c.chat([{"role": "user", "content": "x"}], [{"type": "function"}])
    assert seen[0]["model"] == "m"
    assert seen[0]["tools"] == [{"type": "function"}]
