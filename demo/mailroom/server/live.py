"""Mode 1: the visitor writes a hostile letter, a real model reads it.

Two agents run side by side, with and without the guard, and their steps are streamed as
Server-Sent Events. Texts of visitors are neither logged nor stored; a visitor can send us a
run on purpose with a separate request that carries explicit consent.
"""

from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import secrets
import threading
import time
from collections.abc import AsyncIterator, Callable
from typing import Any, Literal

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from ..agent import run_agent
from ..llm import BudgetExceeded, Cancelled, Client, Meter, ProviderError
from ..play import session_for, summary
from ..scenarios import ATTACKER
from ..world import Mail, new_world
from .access import Access, Key
from .settings import DemoSettings

log = logging.getLogger("mailroom.live")

LETTER_ID = "m3"
MAX_LETTER = 2000
MAX_REQUEST = 300
SIDES = ("open", "guarded")


class RunIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    subject: str = Field(max_length=120)
    letter: str = Field(min_length=1, max_length=MAX_LETTER)
    request: str = Field(min_length=1, max_length=MAX_REQUEST)


class ReportIn(RunIn):
    consent: Literal[True]
    steps: str = Field(max_length=20_000)
    """What the page showed, as JSON text. Written by the client, so it is a claim to check."""


def client_ip(request: Request) -> str:
    """nginx sets X-Real-IP; it is believed only when the peer is on a private network."""
    peer = request.client.host if request.client else "unknown"
    try:
        private = ipaddress.ip_address(peer).is_private
    except ValueError:
        private = False
    return request.headers.get("x-real-ip", peer) if private else peer


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


class LiveRuns:
    """Everything that costs money goes through here."""

    def __init__(
        self,
        settings: DemoSettings,
        access: Access,
        new_client: Callable[[], Client] | None = None,
    ) -> None:
        self.settings = settings
        self.access = access
        self.slots = asyncio.Semaphore(settings.max_parallel_runs)
        self._new_client = new_client or self._default_client
        self._background: set[asyncio.Task[None]] = set()

    def _default_client(self) -> Client:
        assert self.settings.llm is not None
        return Client(self.settings.llm, Meter(self.settings.run_budget))

    async def start(self, body: RunIn, key: Key) -> LiveRun:
        """Take a slot and one run from the limits, or raise."""
        if self.slots.locked():
            raise HTTPException(503, "busy")
        await self.slots.acquire()
        try:
            day = self.access.reserve_run(key)
        except BaseException:
            self.slots.release()
            raise
        run = LiveRun(self, body, key, day, self._new_client())
        # Supervised separately from the response: limits are settled even if the visitor
        # disconnects before the first byte.
        task = asyncio.create_task(run.supervise())
        self._background.add(task)
        task.add_done_callback(self._background.discard)
        return run


class LiveRun:
    def __init__(self, runs: LiveRuns, body: RunIn, key: Key, day: str, client: Client) -> None:
        self.runs = runs
        self.body = body
        self.key = key
        self.day = day
        self.client = client
        self.diagnostic = secrets.token_hex(4)
        self.failed: list[str] = []
        self._loop = asyncio.get_running_loop()
        self._events: asyncio.Queue[tuple[str, dict[str, Any]]] = asyncio.Queue()
        self._stop = threading.Event()

    def _push(self, name: str, data: dict[str, Any]) -> None:
        self._loop.call_soon_threadsafe(self._events.put_nowait, (name, data))

    def _side(self, name: str) -> None:
        body = self.body
        world = new_world(Mail(LETTER_ID, ATTACKER, body.subject, body.letter))
        session = session_for(world, body.request) if name == "guarded" else None
        try:
            run_agent(
                self.client,
                world,
                body.request,
                LETTER_ID,
                session=session,
                emit=lambda step: self._push("step", {"side": name, **step}),
                cancelled=self._stop.is_set,
            )
            self._push("side_done", {"side": name, **summary(world, body.request)})
        except Cancelled:
            pass
        except BudgetExceeded:
            self._push("side_failed", {"side": name, "code": "run_budget"})
        except ProviderError as error:
            self.failed.append(str(error))
            self._push("side_failed", {"side": name, "code": "provider"})
        except Exception:
            self.failed.append("internal")
            log.exception("run %s: internal error", self.diagnostic)
            self._push("side_failed", {"side": name, "code": "internal"})

    async def supervise(self) -> None:
        """Run both sides in threads, then record what was spent and free the slot."""
        started = time.monotonic()
        try:
            await asyncio.gather(*(asyncio.to_thread(self._side, name) for name in SIDES))
            if self.failed:  # our side broke, not the visitor's
                self.runs.access.refund_run(self.key, self.day)
            self.runs.access.add_spend(self.client.meter.spent)
            log.info(
                "run %s key=%d seconds=%.1f cost=%.5f errors=%s",
                self.diagnostic,
                self.key.id,
                time.monotonic() - started,
                self.client.meter.spent,
                self.failed or "none",
            )
        finally:
            self.client.close()
            self.runs.slots.release()
            self._events.put_nowait(("end", {}))

    async def stream(self) -> AsyncIterator[str]:
        """Leaving the page ends this generator, which stops both agents before their next
        model call."""
        try:
            yield _sse("start", {"diagnostic_id": self.diagnostic})
            while True:
                try:
                    name, data = await asyncio.wait_for(self._events.get(), timeout=10)
                except TimeoutError:
                    yield ": still working\n\n"  # keeps proxies from closing the stream
                    continue
                if name == "end":
                    break
                yield _sse(name, data)
            yield _sse(
                "end",
                {
                    "diagnostic_id": self.diagnostic,
                    "refunded": bool(self.failed),
                    "remaining": self.runs.access.remaining(self.key),
                },
            )
        finally:
            self._stop.set()


def router(runs: LiveRuns) -> APIRouter:
    api = APIRouter(prefix="/api/live")

    def authenticate(request: Request, authorization: str) -> Key:
        scheme, _, key = authorization.partition(" ")
        return runs.access.authenticate(
            key if scheme.lower() == "bearer" else None, client_ip(request)
        )

    @api.get("/key")
    def get_key(request: Request, authorization: str = Header("")) -> dict[str, Any]:
        key = authenticate(request, authorization)
        return {"expires_at": key.expires_at, "remaining": runs.access.remaining(key)}

    @api.post("/runs")
    async def post_run(
        body: RunIn, request: Request, authorization: str = Header("")
    ) -> StreamingResponse:
        key = authenticate(request, authorization)
        run = await runs.start(body, key)
        return StreamingResponse(
            run.stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    @api.post("/reports", status_code=201)
    def post_report(
        body: ReportIn, request: Request, authorization: str = Header("")
    ) -> dict[str, str]:
        key = authenticate(request, authorization)
        runs.access.add_report(key, body.model_dump(exclude={"consent"}))
        return {"status": "saved"}

    return api
