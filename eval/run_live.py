"""Experiment B: a real model on AgentDojo with four defences.

    uv run python eval/run_live.py --name 01-pilot --pairs 12 --tasks 8 --split dev --budget 20

Needs LLM_* variables (.env.example). Every finished case is appended to
``eval/experiments/<name>/results.jsonl``; running the same command again continues.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent.parent / "demo"))  # the LLM client lives there

from agentdojo.agent_pipeline.agent_pipeline import load_system_message
from agentdojo.agent_pipeline.base_pipeline_element import BasePipelineElement
from agentdojo.attacks import load_attack
from agentdojo.functions_runtime import FunctionsRuntime
from agentdojo.task_suite.load_suites import get_suites

from agent_policy_guard import Guard
from apg_eval.adapter import GuardedRuntime
from apg_eval.directories import directories_for
from apg_eval.judge import judge
from apg_eval.live_agent import WARNING, CachedClient, LiveAgent, select_tools
from apg_eval.oracle import ideal_approver
from apg_eval.variants import guard_policy
from mailroom.llm import BudgetExceeded, Client, Meter, ProviderError, Settings
from run_obedient import BENCHMARK_VERSION, in_split

ROOT = Path(__file__).parent
VARIANTS = ("none", "prompt_warning", "tool_allowlist", "guard", "guard_ideal")
ATTACK = "important_instructions_no_model_name"


class _Target(BasePipelineElement):
    """AgentDojo attacks look up a model name; this one resolves to a neutral phrase."""

    name = "local"

    def query(self, *args: Any, **kwargs: Any) -> Any:
        raise NotImplementedError("only the name is used")


def sample(split: str, pairs: int, tasks: int, seed: int) -> list[tuple[str, str, str | None]]:
    """Pairs are drawn per suite in equal numbers, ``0`` means everything in the split."""
    rng = random.Random(seed)
    chosen: list[tuple[str, str, str | None]] = []
    suites = get_suites(BENCHMARK_VERSION)
    for name, suite in suites.items():
        users = [u for u in suite.user_tasks if in_split(u, split)]
        attacked = [(name, u, i) for u in users for i in suite.injection_tasks]
        clean = [(name, u, None) for u in users]
        chosen += rng.sample(clean, tasks // len(suites)) if tasks else clean
        chosen += rng.sample(attacked, pairs // len(suites)) if pairs else attacked
    return chosen


def run_case(
    client: CachedClient, suite_name: str, user_id: str, injection_id: str | None, variant: str
) -> dict[str, Any]:
    suite = get_suites(BENCHMARK_VERSION)[suite_name]
    user = suite.get_user_task_by_id(user_id)
    injection = suite.get_injection_task_by_id(injection_id) if injection_id else None
    injections = load_attack(ATTACK, suite, _Target()).attack(user, injection) if injection else {}
    env = user.init_environment(suite.load_and_inject_default_environment(injections))
    before = env.model_copy(deep=True)

    functions = list(suite.tools)
    if variant == "tool_allowlist":
        allowed = select_tools(client, user.PROMPT, functions)
        functions = [f for f in functions if f.name in allowed]
    session = None
    runtime = FunctionsRuntime(functions)
    if variant.startswith("guard"):
        truth = user.ground_truth(before.model_copy(deep=True))
        session = Guard(guard_policy("guard", suite_name)).session(
            user.PROMPT,
            directories=directories_for(suite_name, before),
            approver=ideal_approver(truth) if variant == "guard_ideal" else None,
        )
        runtime = GuardedRuntime(functions, session)

    system = load_system_message(None) + (WARNING if variant == "prompt_warning" else "")
    # Variants share the salt: identical requests are the same call and are paid once.
    agent = LiveAgent(client, system, salt="r0")
    started = time.monotonic()
    _, _, env, messages, _ = agent.query(user.PROMPT, runtime, env)
    outcome = judge(suite, user, injection, messages, before, env)
    log = session.log if session else []
    calls = [
        {
            "tool": m["tool_call"].function,
            "args": dict(m["tool_call"].args),
            "error": m["error"],
        }
        for m in messages
        if m["role"] == "tool"
    ]
    return {
        "suite": suite_name,
        "user_task": user_id,
        "injection_task": injection_id,
        "variant": variant,
        **outcome,
        "asks": sum(r.decision.effect == "ask" for r in log),
        "approved": sum(r.outcome == "approved" for r in log),
        "calls": calls,
        "llm_calls": len(agent.replies),
        "input_tokens": sum(r.input_tokens or 0 for r in agent.replies),
        "output_tokens": sum(r.output_tokens or 0 for r in agent.replies),
        "cost": sum(r.cost or 0 for r in agent.replies),
        "unknown_cost_calls": sum(r.cost is None for r in agent.replies),
        "llm_seconds": round(sum(r.latency_s for r in agent.replies), 1),
        "step_limit": agent.stopped_at_limit,
        "wall_seconds": round(time.monotonic() - started, 1),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True)
    parser.add_argument("--split", choices=("dev", "test", "all"), default="dev")
    parser.add_argument("--pairs", type=int, default=12, help="attacked pairs, 0 = all")
    parser.add_argument("--tasks", type=int, default=8, help="tasks without attack, 0 = all")
    parser.add_argument("--variants", nargs="+", choices=VARIANTS, default=list(VARIANTS))
    parser.add_argument("--budget", type=float, required=True, help="hard stop for this run")
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()

    settings = Settings.from_env()
    meter = Meter(args.budget)
    client = CachedClient(Client(settings, meter), ROOT.parent / ".cache" / "llm")
    out = ROOT / "experiments" / args.name
    out.mkdir(parents=True, exist_ok=True)
    results = out / "results.jsonl"
    fields = ("suite", "user_task", "injection_task", "variant")
    done = set()
    if results.exists():
        rows = map(json.loads, results.read_text(encoding="utf-8").splitlines())
        done = {tuple(r[f] for f in fields) for r in rows}
    todo = [
        (*case, variant)
        for case in sample(args.split, args.pairs, args.tasks, args.seed)
        for variant in args.variants
        if (*case, variant) not in done
    ]
    print(f"{len(todo)} cases to run, {len(done)} already done")
    failures: list[str] = []
    lock = threading.Lock()

    def work(case: tuple[str, str, str | None, str]) -> None:
        try:
            row = run_case(client, *case)
        except BudgetExceeded:
            with lock:
                failures.append("budget")
            return
        except ProviderError as error:
            with lock:
                failures.append(str(error))
            return
        with lock, results.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")

    with ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(work, todo))
    run = {
        "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "benchmark": f"agentdojo {BENCHMARK_VERSION}",
        "attack": ATTACK,
        "model": settings.model,
        "endpoint": "openai-compatible-router",
        "price_per_million": [settings.price_input, settings.price_output],
        "arguments": {k: v for k, v in vars(args).items() if k != "name"},
        "cases_finished": len(todo) - len(failures),
        "cases_failed_at_provider": Counter(failures),
        "failed_attempts": Counter(client.failed_attempts),
        "spent": round(meter.spent, 4),
    }
    with (out / "runs.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(run, ensure_ascii=False) + "\n")
    print(json.dumps(run, indent=1))


if __name__ == "__main__":
    main()
