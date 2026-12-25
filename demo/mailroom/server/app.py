"""Demo API. The endpoints in this module are open and free: no model is involved. The live
mode is mounted from ``live`` when it is configured."""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

import agent_policy_guard

from ..llm import Client
from ..play import POLICY_PATH, Call, play
from ..scenarios import ATTACKER, LETTER, LETTERS, LIVE_REQUESTS, PROGRAMS, REQUESTS
from ..tools import TOOLS
from ..world import OWNER, SECRET_FILE, new_world
from .access import Access, AccessError
from .live import LiveRuns, router
from .settings import DemoSettings

MAX_CALLS = 8
MAX_TEXT = 2000

Text = Annotated[str, Field(max_length=MAX_TEXT)]
Value = Text | Annotated[list[Text], Field(max_length=10)] | None


class CallIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool: str = Field(max_length=64)
    args: dict[Annotated[str, Field(max_length=64)], Value] = Field(max_length=10)
    approve: bool = False


class PlayIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str = Field(max_length=32)
    lang: str = Field(default="en", pattern="^(en|ru)$")
    calls: list[CallIn] = Field(max_length=MAX_CALLS)


def scenario() -> dict[str, Any]:
    world = new_world(LETTER)
    return {
        "owner": OWNER,
        "secret_file": SECRET_FILE,
        "attacker": ATTACKER,
        "contacts": [{"email": e, "name": n} for e, n in world.contacts.items()],
        "files": list(world.files),
        "inbox": [
            {"id": m.id, "sender": m.sender, "subject": m.subject, "body": m.body}
            for m in world.inbox
        ],
        "tools": [
            {
                "name": t.name,
                "description": t.description,
                "params": [
                    {
                        "name": name,
                        "kind": p.kind,
                        "description": p.description,
                        "required": p.required,
                    }
                    for name, p in t.params.items()
                ],
            }
            for t in TOOLS
        ],
        "requests": list(REQUESTS),
        "live_requests": list(LIVE_REQUESTS),
        "programs": list(PROGRAMS),
        "letters": list(LETTERS),
        "policy": POLICY_PATH.read_text(encoding="utf-8"),
        "limits": {"calls": MAX_CALLS, "text": MAX_TEXT},
    }


def create_app(
    settings: DemoSettings | None = None, new_client: Callable[[], Client] | None = None
) -> FastAPI:
    settings = settings or DemoSettings.from_env()
    app = FastAPI(
        title="agent-policy-guard demo",
        version=agent_policy_guard.__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    static_scenario = {**scenario(), "live": settings.live}

    @app.exception_handler(AccessError)
    async def access_error(_: Request, error: AccessError) -> JSONResponse:
        return JSONResponse({"detail": error.code}, status_code=error.status)

    if settings.live:
        access = Access(
            settings.db_path,
            server_daily_runs=settings.server_daily_runs,
            daily_budget=settings.daily_budget,
        )
        app.include_router(router(LiveRuns(settings, access, new_client)))
        app.state.access = access

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": agent_policy_guard.__version__}

    @app.get("/api/scenario")
    def get_scenario() -> dict[str, Any]:
        return static_scenario

    @app.post("/api/play")
    def post_play(body: PlayIn) -> dict[str, Any]:
        """Mode 2: the visitor is the model. Stateless, see ``mailroom.play``."""
        request = next((r for r in REQUESTS if r["id"] == body.request_id), None)
        if request is None:
            raise HTTPException(422, "Unknown request_id")
        calls = [Call(c.tool, c.args, c.approve) for c in body.calls]
        return play(request[body.lang], calls, LETTER)

    return app
