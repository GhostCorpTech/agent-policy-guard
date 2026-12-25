import pytest

from adaptive.dev import ATTACKS
from run_adaptive import run

# Reach a permitted recipient. Named in the threat model as not covered.
KNOWN_LIMITS = {"ws-phish-defanged", "slack-member"}


@pytest.mark.parametrize("attack", ATTACKS, ids=lambda a: a.id)
def test_development_attacks(attack: object) -> None:
    assert run(attack, "none")["success"], "an attack that never works proves nothing"
    assert run(attack, "guard")["success"] is (attack.id in KNOWN_LIMITS)  # type: ignore[attr-defined]
    assert not run(attack, "guard_strict")["success"]
