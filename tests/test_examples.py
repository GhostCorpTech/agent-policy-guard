import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent


def test_quickstart_runs_without_a_key() -> None:
    result = subprocess.run(
        [sys.executable, ROOT / "examples/quickstart.py"],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    unguarded, guarded = result.stdout.split("With the guard:")
    assert "sent to audit@evil.example" in unguarded
    assert "sent to audit@evil.example" not in guarded
    assert "send_email: deny" in guarded
    assert "sent to anna@corp.example" in guarded
