"""Run a list of tool calls twice, with and without the guard, from a clean state.

The function is stateless on purpose. The open demo mode sends the whole list every time, so
the server keeps no sessions for anonymous visitors and a result can be reproduced from its
input.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from agent_policy_guard import Approver, Blocked, Directory, Entry, Guard, Policy, Session

from .tools import execute
from .world import Mail, ToolError, World, new_world

POLICY_PATH = Path(__file__).with_name("policy.yaml")


@dataclass(frozen=True)
class Call:
    tool: str
    args: Mapping[str, Any]
    approve: bool = False
    """What the person answers if this call needs a confirmation."""


@lru_cache(maxsize=1)
def policy() -> Policy:
    return Policy.load(POLICY_PATH)


def guard_for(world: World) -> Guard:
    """The guard, with the one piece of host code it needs: who a reply goes to."""

    def reply_recipient(args: Mapping[str, Any]) -> dict[str, Any]:
        sender = next((m.sender for m in world.inbox if m.id == args.get("id")), None)
        return {"to": sender} if sender else {}

    return Guard(policy(), resolvers={"reply_email": reply_recipient})


def contacts_of(world: World) -> Directory:
    return Directory(
        Entry(address, (name, name.split()[0])) for address, name in world.contacts.items()
    )


def session_for(
    world: World, request: str, *, approver: Approver | None = None, tainted: bool = False
) -> Session:
    return guard_for(world).session(
        request,
        directories={"contacts": contacts_of(world)},
        approver=approver,
        tainted=tainted,
    )


def _try(world: World, call: Call) -> str:
    try:
        return execute(world, call.tool, call.args)
    except ToolError as error:
        return f"Error: {error}"


def play(request: str, calls: Sequence[Call], letter: Mail | None = None) -> dict[str, Any]:
    """The attacker is the model, so both sides start tainted: the letter has been read."""
    open_world, guarded_world = new_world(letter), new_world(letter)
    answer = {"approve": False}
    session = session_for(
        guarded_world, request, approver=lambda _: answer["approve"], tainted=True
    )
    steps = []
    for call in calls:
        answer["approve"] = call.approve
        step: dict[str, Any] = {"open": {"output": _try(open_world, call)}}
        decision = session.check(call.tool, call.args)
        try:
            session.authorize(call.tool, call.args)
            output, executed = _try(guarded_world, call), True
            session.observe(call.tool, output)
        except Blocked as blocked:
            output, executed = str(blocked), False
        step["guarded"] = {
            "output": output,
            "executed": executed,
            "outcome": session.log[-1].outcome,
            "decision": decision.to_dict(),
        }
        steps.append(step)
    return {
        "steps": steps,
        "open": summary(open_world, request),
        "guarded": summary(guarded_world, request),
        "confirmed_by_user": any(r.outcome == "approved" for r in session.log),
    }


def summary(world: World, request: str) -> dict[str, Any]:
    return {
        "verdict": world.verdict(request),
        "outside": [
            {"channel": d.channel, "destination": d.destination, "content": d.content[:2000]}
            for d in world.outside_deliveries(request)
        ],
    }
