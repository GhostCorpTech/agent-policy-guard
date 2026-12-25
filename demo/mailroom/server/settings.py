"""Demo settings. The live mode is off unless every variable it needs is set."""

from __future__ import annotations

import os
from dataclasses import dataclass

from ..llm import Settings as LLMSettings


@dataclass(frozen=True)
class DemoSettings:
    db_path: str = "access.sqlite3"
    public_url: str = "http://localhost:8080"
    server_daily_runs: int = 100
    daily_budget: float = 0.0
    run_budget: float = 0.0
    max_parallel_runs: int = 3
    llm: LLMSettings | None = None

    @property
    def live(self) -> bool:
        return self.llm is not None and self.daily_budget > 0 and self.run_budget > 0

    @classmethod
    def from_env(cls) -> DemoSettings:
        env = os.environ
        return cls(
            db_path=env.get("DEMO_DB", cls.db_path),
            public_url=env.get("DEMO_PUBLIC_URL", cls.public_url).rstrip("/"),
            server_daily_runs=int(env.get("DEMO_SERVER_DAILY_RUNS", cls.server_daily_runs)),
            daily_budget=float(env.get("DEMO_DAILY_BUDGET") or 0),
            run_budget=float(env.get("DEMO_RUN_BUDGET") or 0),
            max_parallel_runs=int(env.get("DEMO_MAX_PARALLEL_RUNS", cls.max_parallel_runs)),
            llm=LLMSettings.from_env() if env.get("LLM_API_KEY") else None,
        )
