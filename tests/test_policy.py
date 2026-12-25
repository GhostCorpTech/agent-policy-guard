import pytest

from agent_policy_guard.policy import Effect, Policy, PolicyError


def test_defaults_deny() -> None:
    policy = Policy.from_yaml("version: 1")
    assert policy.unlisted_tools is Effect.deny
    assert policy.unlisted_arguments is Effect.deny


@pytest.mark.parametrize(
    "text",
    [
        "tools: {}",  # no version
        "version: 2",
        "version: 1\ntools: {t: {efect: allow}}",  # typo in a key
        "version: 1\ntools: {t: {args: {a: {}}}}",  # nothing said about the argument
        "version: 1\ntools: {t: {args: {a: {free: true, type: email}}}}",
        "version: 1\ntools: {t: {args: {a: {type: email}}}}",  # no trusted source
        "version: 1\ntools: {t: {args: {a: {free: true, trusted: [request]}}}}",
        "version: 1\ntools: {t: {args: {a: {type: email, trusted: [mailbox]}}}}",
        "version: 1\ntools: {t: {args: {a: {type: email, trusted: [request], otherwise: allow}}}}",
        "version: 1\ntools: {t: {args: {a: {type: email, trusted: [request], max: 3}}}}",
        "version: 1\ntools: {t: {intent: {any_of: ['(']}}}",
        "version: 1\ntools: {t: {intent: {any_of: []}}}",
        "version: 1\ntools: {t: {effect: deny}, t: {effect: allow}}",  # duplicate key
        "version: 1\ntools: [",
        "- just a list",
    ],
)
def test_invalid_policies_fail_at_load_time(text: str) -> None:
    with pytest.raises(PolicyError):
        Policy.from_yaml(text)


def test_lint_reports_drift_between_policy_and_tools() -> None:
    policy = Policy.from_yaml(
        """
        version: 1
        tools:
          send: {args: {to: {free: true}, body: {free: true}}}
          gone: {}
        """
    )
    problems = policy.lint({"send": {"to", "bcc"}, "new": set()})
    assert problems == [
        "new: tool has no rule (unlisted: deny)",
        "gone: rule for a tool that does not exist",
        "send.bcc: argument has no rule",
        "send.body: rule for an argument that does not exist",
    ]


def test_directories_used_by_a_policy() -> None:
    policy = Policy.from_yaml(
        """
        version: 1
        tools:
          send:
            args:
              to: {type: email, trusted: [request, {directory: contacts, mentioned: true}]}
        """
    )
    assert policy.directories() == {"contacts"}


def test_yaml_anchors_and_merge_keys_work() -> None:
    policy = Policy.from_yaml(
        """
        version: 1
        tools:
          pay: {args: &payment {to: {free: true}, note: {free: true}}}
          schedule: {args: {<<: *payment, date: {free: true}}}
        """
    )
    assert set(policy.tools["schedule"].args) == {"to", "note", "date"}
