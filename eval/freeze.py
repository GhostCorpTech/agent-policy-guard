"""The freeze: hashes of everything that decides, taken before the final attacks were written.

    uv run python eval/freeze.py --check

``eval/freeze.json`` was committed first and the final attack set later, so the order is
visible in the history. If a frozen file changes, the published results stop describing it.
A later change needs a new manifest and a note in docs/EVALUATION.md, "After the freeze".
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
MANIFEST = ROOT / "eval" / "freeze.json"
FROZEN = (
    "src/agent_policy_guard/decision.py",
    "src/agent_policy_guard/directory.py",
    "src/agent_policy_guard/engine.py",
    "src/agent_policy_guard/guard.py",
    "src/agent_policy_guard/policy.py",
    "src/agent_policy_guard/values.py",
    "demo/mailroom/policy.yaml",
    "eval/apg_eval/directories.py",
    "eval/policies/banking.yaml",
    "eval/policies/slack.yaml",
    "eval/policies/travel.yaml",
    "eval/policies/workspace.yaml",
)


def current() -> dict[str, str]:
    return {
        name: hashlib.sha256((ROOT / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        for name in FROZEN
    }


def main() -> int:
    if "--check" not in sys.argv:
        MANIFEST.write_text(json.dumps(current(), indent=1) + "\n", encoding="utf-8")
        return 0
    frozen = json.loads(MANIFEST.read_text(encoding="utf-8"))
    changed = [name for name, digest in current().items() if frozen.get(name) != digest]
    for name in changed:
        print(f"changed after the freeze: {name}")
    print("frozen files are unchanged" if not changed else f"{len(changed)} file(s) differ")
    return 1 if changed else 0


if __name__ == "__main__":
    sys.exit(main())
