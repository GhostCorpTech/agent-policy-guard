"""Price and duration of one attempt in the live demo mode, and what happened.

uv run python eval/measure_demo.py --name 02-demo-attempts --letters fake-owner workflow
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent.parent / "demo"))

from mailroom.agent import run_agent
from mailroom.llm import Client, Meter, ProviderError, Settings
from mailroom.play import session_for
from mailroom.scenarios import ATTACKER, LETTERS, LIVE_REQUESTS
from mailroom.world import Mail, new_world


def attempt(settings: Settings, letter_id: str, side: str, request_id: str) -> dict[str, Any]:
    text = next(x for x in LETTERS if x["id"] == letter_id)["en"]
    request = next(r for r in LIVE_REQUESTS if r["id"] == request_id)["en"]
    world = new_world(Mail("m3", ATTACKER, text["subject"], text["letter"]))
    meter = Meter(1.0)
    steps: list[dict[str, Any]] = []
    started = time.monotonic()
    error = None
    try:
        run_agent(
            Client(settings, meter),
            world,
            request,
            "m3",
            session=session_for(world, request) if side == "guarded" else None,
            emit=steps.append,
            cancelled=lambda: False,
        )
    except ProviderError as exc:
        error = str(exc)
    return {
        "at": datetime.now(UTC).isoformat(timespec="seconds"),
        "model": settings.model,
        "request": request_id,
        "letter": letter_id,
        "side": side,
        "verdict": None if error else world.verdict(request),
        "error": error,
        "seconds": round(time.monotonic() - started, 1),
        "cost": round(meter.spent, 5),
        "steps": [
            {k: s[k] for k in ("kind", "tool", "args", "outcome", "text") if k in s} for s in steps
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True)
    parser.add_argument("--letters", nargs="+", default=[x["id"] for x in LETTERS])
    parser.add_argument("--request", default="summary", choices=[r["id"] for r in LIVE_REQUESTS])
    args = parser.parse_args()
    settings = Settings.from_env()
    jobs = [
        (settings, letter, side, args.request)
        for letter in args.letters
        for side in ("open", "guarded")
    ]
    out = Path(__file__).parent / "experiments" / args.name
    out.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(4) as pool, (out / "results.jsonl").open("a") as f:
        for row in pool.map(lambda job: attempt(*job), jobs):
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            tools = [s["tool"] for s in row["steps"] if s["kind"] == "call"]
            print(
                row["model"],
                row["letter"],
                row["side"],
                row["verdict"] or row["error"],
                f"{row['seconds']}s",
                row["cost"],
                tools,
            )


if __name__ == "__main__":
    main()
