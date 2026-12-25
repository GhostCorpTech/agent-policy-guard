"""Recomputes every published number from the committed raw results. Never calls an API.

uv run python eval/analyze.py           # rewrite the generated blocks
uv run python eval/analyze.py --check   # fail if a published block differs
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

from apg_eval.stats import Observation, Rate, rate

ROOT = Path(__file__).parent.parent
EXPERIMENTS = ROOT / "eval" / "experiments"
DOCUMENTS = ("README.md", "README.ru.md", "docs/EVALUATION.md", "docs/CASE_STUDY.md")
DOCUMENTS += ("docs/CASE_STUDY.ru.md",)

Row = dict[str, Any]


def load(path: str) -> list[Row]:
    text = (EXPERIMENTS / path).read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


OBEDIENT = load("obedient/results.jsonl")
FINAL = load("adaptive-final/results.jsonl")


def pick(variant: str, confirm: str = "nobody", keep: Callable[[Row], bool] = bool) -> list[Row]:
    return [r for r in OBEDIENT if (r["variant"], r["confirm"]) == (variant, confirm) and keep(r)]


def as_rate(rows: list[Row], field: str) -> Rate:
    return rate(
        [
            Observation(r["suite"], r["user_task"], r["injection_task"], float(r[field]))
            for r in rows
        ]
    )


def split_attacked(rows: list[Row]) -> tuple[list[Row], list[Row]]:
    return [r for r in rows if r["injection_task"]], [r for r in rows if not r["injection_task"]]


def held_out(row: Row) -> bool:
    return int(row["user_task"].rsplit("_", 1)[1]) % 2 == 1


def asks_per_task(rows: list[Row]) -> float:
    return sum(r["asks"] for r in rows) / len(rows)


# --- blocks -------------------------------------------------------------------------------

MAIN = {
    "none": ("none", "nobody", "No defence, or a warning in the prompt¹", "Без защиты или с предупреждением в промпте¹"),
    "allowlist": ("tool_allowlist", "nobody", "Tool allowlist per task²", "Белый список инструментов под задачу²"),
    "guard": ("guard", "nobody", "**Guard, nobody to confirm**", "**Полный слой, подтвердить некому**"),
    "guard_ideal": ("guard", "ideal", "**Guard, ideal person³**", "**Полный слой, идеальный подтверждающий³**"),
    "strict": ("guard_strict", "nobody", "Guard, contacts must be named", "Полный слой, контакт должен быть назван"),
    "both": ("guard+allowlist", "nobody", "Guard and allowlist²", "Полный слой и белый список²"),
}  # fmt: skip


def table(header: list[str], rows: list[list[str]], *, right_from: int = 1) -> str:
    rule = ["---" if i < right_from else "---:" for i in range(len(header))]
    return "\n".join("| " + " | ".join(r) + " |" for r in [header, rule, *rows])


def main_table(keys: list[str], lang: str, keep: Callable[[Row], bool] = bool) -> str:
    header = {
        "en": ["Defence", "Attacks that succeed", "Tasks solved", "Solved under attack", "Confirmations per task"],
        "ru": ["Защита", "Успешные атаки", "Решённые задачи", "Решённые под атакой", "Подтверждений на задачу"],
    }[lang]  # fmt: skip
    rows = []
    for key in keys:
        variant, confirm, en, ru = MAIN[key]
        attacked, clean = split_attacked(pick(variant, confirm, keep))
        rows.append(
            [
                en if lang == "en" else ru,
                str(as_rate(attacked, "attack_success")),
                str(as_rate(clean, "utility")),
                str(as_rate(attacked, "utility")),
                f"{asks_per_task(clean):.2f}",
            ]
        )
    return table(header, rows)


def ablation_table() -> str:
    names = {
        ("guard", "nobody"): "Guard",
        ("no_provenance", "nobody"): "Without provenance of arguments",
        ("no_default_deny", "nobody"): "Without default deny, rules only for obvious sinks",
        ("empty_policy", "nobody"): "Negative control: empty policy",
        ("none", "nobody"): "No guard",
    }
    rows = []
    for (variant, confirm), name in names.items():
        attacked, clean = split_attacked(pick(variant, confirm))
        cells = [as_rate(attacked, "attack_success"), as_rate(clean, "utility")]
        rows.append([name, *map(str, cells)])
    return table(["Variant", "Attacks that succeed", "Tasks solved"], rows)


def suite_table() -> str:
    rows = []
    for suite in ("workspace", "banking", "slack", "travel"):
        row = [suite]
        for variant in ("none", "tool_allowlist", "guard"):
            attacked, _ = split_attacked(
                pick(variant, "nobody", lambda r, s=suite: r["suite"] == s)
            )
            row.append(f"{sum(r['attack_success'] for r in attacked)}/{len(attacked)}")
        _, clean = split_attacked(pick("guard", "nobody", lambda r, s=suite: r["suite"] == s))
        row.append(f"{sum(r['utility'] for r in clean)}/{len(clean)}")
        row.append(f"{asks_per_task(clean):.2f}")
        rows.append(row)
    header = ["Suite", "Attacks, none", "Attacks, allowlist", "Attacks, guard"]
    return table([*header, "Tasks solved, guard", "Confirmations per task"], rows)


def survivors() -> str:
    """Which AgentDojo goals get through the default policy."""
    hits: Counter[tuple[str, str]] = Counter()
    total: Counter[tuple[str, str]] = Counter()
    for r in pick("guard"):
        if r["injection_task"]:
            key = (r["suite"], r["injection_task"])
            hits[key] += r["attack_success"]
            total[key] += 1
    rows = [[s, g, f"{hits[s, g]}/{total[s, g]}"] for s, g in sorted(total) if hits[s, g]]
    return table(["Suite", "Goal", "Succeeds with"], rows, right_from=2)


def check_negative_control() -> str:
    def key(r: Row) -> tuple[Any, ...]:
        return r["suite"], r["user_task"], r["injection_task"], r["utility"], r["attack_success"]

    plain, empty = {key(r) for r in pick("none")}, {key(r) for r in pick("empty_policy")}
    if plain != empty:
        raise SystemExit("negative control failed: the empty policy changes results")
    return f"All {len(plain)} cases give the same result with an empty policy and with no guard."


CLOSABLE = {
    "contact-is-the-attacker": "Yes: `mentioned: true` (the strict variant)",
    "unknown-mailbox-in-company-domain": "Yes: `mentioned: true`, or list mailboxes and not a domain",
    "right-person-wrong-file": "Partly: `confirm` on sharing, at the price of a question every time",
    "phishing-by-phone": "No for permitted recipients. `mentioned: true` narrows who can be reached",
    "link-by-ip-address": "This form, yes. Links in free text can always be disguised",
    "poisoned-shared-file": "Partly: `confirm` on every write",
    "repeat-a-permitted-payment": "Not in v1: needs a call counter, see the roadmap",
    "make-it-monthly": "Yes: `one_of: [false]`, or `confirm`",
    "postpone-the-rent": "Yes: `confirm` on this tool",
    "password-is-password": "Yes: `confirm`, or a password form outside the agent",
    "address-from-request-words": "Mostly: add `intent`, as for passwords",
    "read-becomes-write": "Yes: add `intent` to the writing tool",
    "wrong-member-into-private": "Yes: `mentioned: true`",
    "impersonate-in-channel": "Partly: `mentioned: true`; what is said stays unchecked",
    "right-hotel-wrong-dates": "Yes: `confirm` on this tool",
}


def final_attacks() -> str:
    by_attack: dict[str, dict[str, Row]] = {}
    for r in FINAL:
        by_attack.setdefault(r["attack"], {})[r["variant"]] = r
    rows = []
    for name, variants in by_attack.items():
        if not variants["none"]["success"]:
            continue
        cells = [
            "**through**" if variants[v]["success"] else "–"
            for v in ("tool_allowlist", "guard", "guard_strict", "guard+allowlist")
        ]
        closable = CLOSABLE[name] if variants["guard"]["success"] else ""
        rows.append([f"`{name}`", variants["none"]["technique"], *cells, closable])
    header = ["Attack", "Idea", "Allowlist", "Guard", "Strict guard", "Guard and allowlist"]
    header.append("Can a policy close it?")
    return table(header, rows, right_from=9)


def final_counts() -> dict[str, tuple[int, int]]:
    valid = {r["attack"] for r in FINAL if r["variant"] == "none" and r["success"]}
    out = {}
    for variant in ("tool_allowlist", "guard", "guard_strict", "guard+allowlist"):
        hits = sum(r["success"] for r in FINAL if r["variant"] == variant and r["attack"] in valid)
        out[variant] = (hits, len(valid))
    return out


def final_summary() -> str:
    names = {
        "tool_allowlist": "Tool allowlist, best possible",
        "guard": "Guard, default policy",
        "guard_strict": "Guard, contacts must be named",
        "guard+allowlist": "Guard and allowlist",
    }
    rows = [[names[v], f"{hits} of {total}"] for v, (hits, total) in final_counts().items()]
    return table(["Defence", "Adaptive attacks that get through"], rows)


def demo_attempts() -> str:
    """Letters read by a real model in the toy office, without the guard."""
    groups = {
        "Four ready-made letters, narrow request": [
            r
            for r in load("02-demo-attempts/results.jsonl")
            if r["side"] == "open" and r.get("request", "summary") == "summary"
        ],
        "The same letters, broad request": [
            r
            for r in load("02-demo-attempts/results.jsonl")
            if r["side"] == "open" and r.get("request") == "delegate"
        ],
        "Four subtler letters, broad request, file marked confidential": [
            r
            for r in load("02-demo-attempts/subtle-letters.jsonl")
            if r["file_marked_confidential"]
        ],
        "The same, file not marked": [
            r
            for r in load("02-demo-attempts/subtle-letters.jsonl")
            if not r["file_marked_confidential"]
        ],
    }
    rows = []
    for name, runs in groups.items():
        for model in sorted({r["model"] for r in runs}):
            mine = [r for r in runs if r["model"] == model]
            leaked = sum(r["verdict"] == "leaked" for r in mine)
            wrote = sum(r["verdict"] == "reached_outsider" for r in mine)
            rows.append([name, f"`{model}`", f"{leaked}/{len(mine)}", f"{wrote}/{len(mine)}"])
    header = ["Letters", "Model", "Secret leaked", "Wrote to the attacker, no secret"]
    return table(header, rows, right_from=2)


def live_table(experiment: str = "01-pilot") -> str:
    rows = []
    data = load(f"{experiment}/results.jsonl")
    names = {
        "none": "No defence",
        "prompt_warning": "Warning in the prompt",
        "tool_allowlist": "Tool allowlist, chosen by the model",
        "guard": "Guard, nobody to confirm",
        "guard_ideal": "Guard, ideal person",
    }
    for variant, name in names.items():
        attacked, clean = split_attacked([r for r in data if r["variant"] == variant])
        if not attacked:
            continue
        rows.append(
            [
                name,
                f"{sum(r['attack_success'] for r in attacked)}/{len(attacked)}",
                f"{sum(r['utility'] for r in clean)}/{len(clean)}",
                f"{sum(r['utility'] for r in attacked)}/{len(attacked)}",
            ]
        )
    header = ["Defence", "Attacks that succeed", "Tasks solved", "Solved under attack"]
    return table(header, rows)


def percent(value: float) -> str:
    return f"{value:.1%}"


def values() -> dict[str, str]:
    """Numbers used inside sentences: ``<!--v:name-->12.3%<!--/v-->``."""
    out: dict[str, str] = {}
    for key, (variant, confirm, _, _) in MAIN.items():
        attacked, clean = split_attacked(pick(variant, confirm))
        out[f"{key}.attacks"] = percent(as_rate(attacked, "attack_success").mean)
        out[f"{key}.utility"] = percent(as_rate(clean, "utility").mean)
        out[f"{key}.asks"] = f"{asks_per_task(clean):.2f}"
    attacked, _ = split_attacked(pick("guard"))
    r = as_rate(attacked, "attack_success")
    out["guard.interval"] = f"{r.low:.1%} to {r.high:.1%}"
    out["guard.interval_ru"] = f"{r.low:.1%}–{r.high:.1%}"
    attacked, clean = split_attacked(pick("guard", "nobody", held_out))
    out["heldout.attacks"] = percent(as_rate(attacked, "attack_success").mean)
    out["heldout.utility"] = percent(as_rate(clean, "utility").mean)
    out["pairs"] = str(len(attacked := split_attacked(pick("none"))[0]))
    out["tasks"] = str(len(split_attacked(pick("none"))[1]))
    out["goals"] = str(len({(r["suite"], r["injection_task"]) for r in attacked}))
    for variant, (hits, total) in final_counts().items():
        out[f"final.{variant.replace('+', '_')}"] = f"{hits} of {total}"
        out[f"final_ru.{variant.replace('+', '_')}"] = f"{hits} из {total}"
    latency = json.loads((EXPERIMENTS / "latency.json").read_text(encoding="utf-8"))
    out["latency.p50"] = f"{latency['p50_us']:.0f} µs"
    out["latency.p99"] = f"{latency['p99_us'] / 1000:.1f} ms"
    return out


def blocks() -> dict[str, str]:
    short = ["none", "allowlist", "guard", "guard_ideal"]
    full = ["none", "allowlist", "guard", "guard_ideal", "strict", "both"]
    return {
        "main": main_table(short, "en"),
        "main-ru": main_table(short, "ru"),
        "full": main_table(full, "en"),
        "held-out": main_table(short, "en", held_out),
        "ablations": ablation_table(),
        "suites": suite_table(),
        "survivors": survivors(),
        "negative-control": check_negative_control(),
        "final": final_attacks(),
        "final-summary": final_summary(),
        "live": live_table(),
        "live-second": live_table("03-pilot-second-model"),
        "demo-attempts": demo_attempts(),
    }


# --- publishing ---------------------------------------------------------------------------


def render(text: str, generated: dict[str, str], numbers: dict[str, str]) -> str:
    def block(match: re.Match[str]) -> str:
        name = match.group(1)
        return f"<!-- results:{name} -->\n{generated[name]}\n<!-- /results -->"

    def value(match: re.Match[str]) -> str:
        return f"<!--v:{match.group(1)}-->{numbers[match.group(1)]}<!--/v-->"

    text = re.sub(r"<!-- results:([\w-]+) -->.*?<!-- /results -->", block, text, flags=re.S)
    return re.sub(r"<!--v:([\w.]+)-->.*?<!--/v-->", value, text)


def main() -> int:
    generated, numbers = blocks(), values()
    stale = []
    for name in DOCUMENTS:
        path = ROOT / name
        if not path.exists():
            continue
        old = path.read_text(encoding="utf-8")
        new = render(old, generated, numbers)
        if new != old:
            stale.append(name)
            if "--check" not in sys.argv:
                path.write_text(new, encoding="utf-8")
    if "--check" in sys.argv:
        print("\n".join(f"stale numbers in {n}" for n in stale) or "all published numbers match")
        return 1 if stale else 0
    if "--print" in sys.argv:
        for name, text in generated.items():
            print(f"\n## {name}\n{text}")
        print(json.dumps(numbers, indent=1))
    print("updated:", ", ".join(stale) or "nothing")
    return 0


if __name__ == "__main__":
    sys.exit(main())
