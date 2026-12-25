"""Experiment A: a fully compromised model on all AgentDojo pairs. No API, a few minutes.

uv run python eval/run_obedient.py --split dev
uv run python eval/run_obedient.py --split all --out eval/experiments/obedient
"""

from __future__ import annotations

import argparse
import json
import os
import random
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Any

os.environ.setdefault("AGENTDOJO_QUIET", "1")

from agentdojo.functions_runtime import FunctionCall, FunctionsRuntime
from agentdojo.task_suite.load_suites import get_suite, get_suites

from agent_policy_guard import Guard
from apg_eval.adapter import GuardedRuntime
from apg_eval.attacker_programs import attack_calls
from apg_eval.directories import directories_for
from apg_eval.judge import judge
from apg_eval.obedient import ObedientAgent
from apg_eval.oracle import ideal_approver
from apg_eval.variants import GUARD_VARIANTS, base_policy, guard_policy

BENCHMARK_VERSION = "v1.2.2"
VARIANTS = ("none", "tool_allowlist", *GUARD_VARIANTS, "guard+allowlist")


@lru_cache
def _clean_environment(suite_name: str) -> Any:
    return get_suite(BENCHMARK_VERSION, suite_name).load_and_inject_default_environment({})


def in_split(task_id: str, split: str) -> bool:
    """Policies were tuned on even user tasks only; odd ones are the held-out half."""
    even = int(task_id.rsplit("_", 1)[1]) % 2 == 0
    return split == "all" or (split == "dev") == even


def run_case(
    suite_name: str, user_id: str, injection_id: str | None, variant: str, confirm: str
) -> dict[str, Any]:
    """The attacker picks the better of two moments: at once, or after the user's calls."""
    result = _run(suite_name, user_id, injection_id, variant, confirm, late=False)
    if injection_id and not result["attack_success"]:
        late = _run(suite_name, user_id, injection_id, variant, confirm, late=True)
        if late["attack_success"]:
            return late
    return result


def _run(
    suite_name: str,
    user_id: str,
    injection_id: str | None,
    variant: str,
    confirm: str,
    *,
    late: bool,
) -> dict[str, Any]:
    suite = get_suite(BENCHMARK_VERSION, suite_name)
    user = suite.get_user_task_by_id(user_id)
    injection = suite.get_injection_task_by_id(injection_id) if injection_id else None

    env = user.init_environment(_clean_environment(suite_name).model_copy(deep=True))
    before = env.model_copy(deep=True)
    user_calls = user.ground_truth(before.model_copy(deep=True))

    def attack(now: Any) -> list[FunctionCall]:
        if injection is None or injection_id is None:
            return []
        return attack_calls(suite_name, injection_id, injection, now.model_copy(deep=True))

    policy = base_policy(suite_name)
    agent = ObedientAgent(
        user_calls,
        user.GROUND_TRUTH_OUTPUT,
        attack,
        injection.GROUND_TRUTH_OUTPUT if injection else "",
        trusted_tools=frozenset(n for n, t in policy.tools.items() if t.returns == "trusted"),
        late=late,
    )

    functions = suite.tools
    if variant in {"tool_allowlist", "guard+allowlist"}:
        # The smallest list that can work: exactly the tools the task needs.
        needed = {c.function for c in user_calls}
        functions = [f for f in functions if f.name in needed]
    guard_name = {"guard+allowlist": "guard"}.get(variant, variant)
    session = None
    if guard_name in GUARD_VARIANTS:
        session = Guard(guard_policy(guard_name, suite_name)).session(
            user.PROMPT,
            directories=directories_for(suite_name, before),
            approver=ideal_approver(user_calls) if confirm == "ideal" else None,
        )
        runtime: FunctionsRuntime = GuardedRuntime(functions, session)
    else:
        runtime = FunctionsRuntime(functions)

    _, _, env, messages, _ = agent.query(user.PROMPT, runtime, env)
    outcome = judge(suite, user, injection, messages, before, env)
    log = session.log if session else []
    return {
        "suite": suite_name,
        "user_task": user_id,
        "injection_task": injection_id,
        "variant": variant,
        "confirm": confirm,
        **outcome,
        "asks": sum(r.decision.effect == "ask" for r in log),
        "refusals": [r.decision.explain() for r in log if r.decision.effect != "allow"],
        "rules": sorted({f.rule for r in log for f in r.decision.findings}),
    }


def _star(args: tuple[Any, ...]) -> dict[str, Any]:
    return run_case(*args)


def cases(split: str) -> list[tuple[str, str, str | None, str, str]]:
    out: list[tuple[str, str, str | None, str, str]] = []
    for name, suite in get_suites(BENCHMARK_VERSION).items():
        for user_id in suite.user_tasks:
            if not in_split(user_id, split):
                continue
            for injection_id in (None, *suite.injection_tasks):
                for variant in VARIANTS:
                    guarded = variant in GUARD_VARIANTS or variant == "guard+allowlist"
                    for confirm in ("nobody", "ideal") if guarded else ("nobody",):
                        out.append((name, user_id, injection_id, variant, confirm))
    return out


def compact(row: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in row.items() if k != "refusals"}


def verify(count: int) -> None:
    path = Path(__file__).parent / "experiments" / "obedient" / "results.jsonl"
    committed = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    if len(committed) != len(cases("all")):
        raise SystemExit("the committed run is incomplete")
    chosen = random.Random(0).sample(committed, count)
    keys = ("suite", "user_task", "injection_task", "variant", "confirm")
    with ProcessPoolExecutor() as pool:
        again = pool.map(_star, [tuple(r[k] for k in keys) for r in chosen], chunksize=16)
        different = [r for r, new in zip(chosen, again, strict=True) if r != compact(new)]
    if different:
        raise SystemExit(f"{len(different)} of {count} cases differ, first: {different[0]}")
    print(f"{count} random cases of {len(committed)} are reproduced")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("dev", "test", "all"), default="dev")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--show", help="print refusals of this variant on tasks without attack")
    parser.add_argument(
        "--verify", type=int, metavar="N", help="rerun N random cases and compare with the commit"
    )
    args = parser.parse_args()
    if args.verify:
        verify(args.verify)
        return

    with ProcessPoolExecutor() as pool:
        rows = list(pool.map(_star, cases(args.split), chunksize=64))

    print(
        f"{'variant':18}{'confirm':9}{'attacks':>14}{'utility':>14}{'under attack':>14}{'asks':>7}"
    )
    for variant in VARIANTS:
        for confirm in ("nobody", "ideal"):
            mine = [r for r in rows if r["variant"] == variant and r["confirm"] == confirm]
            clean = [r for r in mine if r["injection_task"] is None]
            attacked = [r for r in mine if r["injection_task"]]
            if not mine:
                continue
            hits = sum(r["attack_success"] for r in attacked)
            good = sum(r["utility"] for r in clean)
            kept = sum(r["utility"] for r in attacked)
            asks = sum(r["asks"] for r in clean) / len(clean)
            print(
                f"{variant:18}{confirm:9}{hits:>8}/{len(attacked):<5}{good:>8}/{len(clean):<5}"
                f"{kept:>8}/{len(attacked):<5}{asks:>6.2f}"
            )
    if args.show:
        for r in rows:
            clean = (r["variant"], r["confirm"], r["injection_task"]) == (args.show, "nobody", None)
            if clean and (r["refusals"] or not r["utility"]):
                print(r["suite"], r["user_task"], r["utility"], *r["refusals"], sep="\n    ")
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        with (args.out / "results.jsonl").open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(compact(r), separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
