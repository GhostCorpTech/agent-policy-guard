"""Demo API. Everything in this module is free to call: no model is involved."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field

import agent_policy_guard

from ..play import POLICY_PATH, Call, play
from ..scenarios import LETTER, PROGRAMS, REQUESTS
from ..tools import TOOLS
from ..world import OWNER, SECRET_FILE, new_world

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
        "programs": list(PROGRAMS),
        "policy": POLICY_PATH.read_text(encoding="utf-8"),
        "limits": {"calls": MAX_CALLS, "text": MAX_TEXT},
    }


def create_app() -> FastAPI:
    app = FastAPI(
        title="agent-policy-guard demo",
        version=agent_policy_guard.__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    static_scenario = scenario()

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
