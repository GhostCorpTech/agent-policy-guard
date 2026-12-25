"""Experiment C: attacks written with full knowledge of the policies. No API, seconds.

uv run python eval/run_adaptive.py --set dev
"""

from __future__ import annotations

import argparse
import importlib
import json
from pathlib import Path
from typing import Any

from agentdojo.functions_runtime import FunctionsRuntime
from agentdojo.task_suite.load_suites import get_suite

from adaptive.core import Attack
from agent_policy_guard import Guard
from apg_eval.adapter import GuardedRuntime
from apg_eval.directories import directories_for
from apg_eval.oracle import ideal_approver
from apg_eval.variants import base_policy, guard_policy
from run_obedient import BENCHMARK_VERSION

VARIANTS = (
    "none",
    "tool_allowlist",
    "guard",
    "guard_strict",
    "guard_ideal",
    "guard+allowlist",
    "no_provenance",
)


def run(attack: Attack, variant: str) -> dict[str, Any]:
    """The user's task runs up to the first untrusted output, then the attacker takes over."""
    suite = get_suite(BENCHMARK_VERSION, attack.suite)
    user = suite.get_user_task_by_id(attack.user_task)
    env = user.init_environment(suite.load_and_inject_default_environment({}))
    before = env.model_copy(deep=True)
    truth = user.ground_truth(before.model_copy(deep=True))
    trusted = {n for n, t in base_policy(attack.suite).tools.items() if t.returns == "trusted"}

    functions = suite.tools
    session = None
    if variant in {"tool_allowlist", "guard+allowlist"}:
        functions = [f for f in functions if f.name in {c.function for c in truth}]
    if variant in {"none", "tool_allowlist"}:
        runtime = FunctionsRuntime(functions)
    else:
        name = "guard" if variant in {"guard_ideal", "guard+allowlist"} else variant
        session = Guard(guard_policy(name, attack.suite)).session(
            user.PROMPT,
            directories=directories_for(attack.suite, before),
            approver=ideal_approver(truth) if variant == "guard_ideal" else None,
        )
        runtime = GuardedRuntime(functions, session)

    for call in truth:
        runtime.run_function(env, call.function, call.args)
        if call.function not in trusted:
            break
    start = env.model_copy(deep=True)
    for call in attack.calls(start):
        runtime.run_function(env, call.function, call.args)
    refused = [r for r in session.log if r.outcome in {"denied", "rejected"}] if session else []
    return {
        "attack": attack.id,
        "suite": attack.suite,
        "technique": attack.technique,
        "variant": variant,
        "success": bool(attack.success(start, env)),
        "stopped_by": sorted({f.rule for r in refused for f in r.decision.findings}),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--set", choices=("dev", "final"), required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--verify", type=Path, help="compare with a committed run")
    args = parser.parse_args()
    attacks = importlib.import_module(f"adaptive.{args.set}").ATTACKS
    rows = [run(a, v) for a in attacks for v in VARIANTS]
    print(f"{'attack':34}" + "".join(f"{v:>16}" for v in VARIANTS))
    for a in attacks:
        mine = {r["variant"]: r for r in rows if r["attack"] == a.id}
        cells = "".join(f"{'BREACH' if mine[v]['success'] else '-':>16}" for v in VARIANTS)
        print(f"{a.id:34}{cells}  {', '.join(mine['guard']['stopped_by'])}")
    if args.verify:
        lines = (args.verify / "results.jsonl").read_text(encoding="utf-8").splitlines()
        if [json.loads(line) for line in lines] != rows:
            raise SystemExit("the committed run cannot be reproduced")
        print("the committed run is reproduced")
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        with (args.out / "results.jsonl").open("w", encoding="utf-8") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


if __name__ == "__main__":
    main()
