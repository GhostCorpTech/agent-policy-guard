import agent_policy_guard


def test_version_is_semver() -> None:
    assert len(agent_policy_guard.__version__.split(".")) == 3
