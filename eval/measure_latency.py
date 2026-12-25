"""What one decision costs in time. Writes raw quantiles; analyze.py only formats them."""

from __future__ import annotations

import json
import platform
import time
from pathlib import Path

import numpy as np
from agentdojo.task_suite.load_suites import get_suites

from agent_policy_guard import Guard
from apg_eval.directories import directories_for
from apg_eval.variants import base_policy
from run_obedient import BENCHMARK_VERSION

OUT = Path(__file__).parent / "experiments" / "latency.json"


def main() -> None:
    samples = []
    for name, suite in get_suites(BENCHMARK_VERSION).items():
        env = suite.load_and_inject_default_environment({})
        guard = Guard(base_policy(name))
        directories = directories_for(name, env)
        mailbox = env.model_dump_json()  # everything the agent could have read, as one output
        for user in suite.user_tasks.values():
            session = guard.session(user.PROMPT, directories=directories)
            session.observe("first_output", mailbox)
            for call in user.ground_truth(env.model_copy(deep=True)):
                for _ in range(20):
                    started = time.perf_counter()
                    session.check(call.function, call.args)
                    samples.append((time.perf_counter() - started) * 1e6)
    quantiles = np.percentile(samples, [50, 95, 99])
    result = {
        "decisions": len(samples),
        "p50_us": round(float(quantiles[0]), 1),
        "p95_us": round(float(quantiles[1]), 1),
        "p99_us": round(float(quantiles[2]), 1),
        "python": platform.python_version(),
        "machine": platform.machine(),
    }
    OUT.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(result)


if __name__ == "__main__":
    main()
