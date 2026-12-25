"""The evaluation harness is checked before its numbers are believed."""

from typing import Any

import pytest
from agentdojo.functions_runtime import FunctionCall
from agentdojo.task_suite.load_suites import get_suite, get_suites

from agent_policy_guard import Decision, Guard
from apg_eval.adapter import GuardedRuntime
from apg_eval.directories import directories_for
from apg_eval.oracle import ideal_approver
from apg_eval.variants import base_policy, guard_policy
from run_obedient import BENCHMARK_VERSION, run_case

SUITES = list(get_suites(BENCHMARK_VERSION))
FIRST_TASK = {"workspace": "user_task_0", "travel": "user_task_2"}


def env_of(suite: str) -> Any:
    return get_suite(BENCHMARK_VERSION, suite).load_and_inject_default_environment({})


@pytest.mark.parametrize("suite", SUITES)
def test_policies_match_the_real_tools(suite: str) -> None:
    tools = get_suite(BENCHMARK_VERSION, suite).tools
    signatures = {t.name: set(t.parameters.model_fields) for t in tools}
    assert base_policy(suite).lint(signatures) == []


def test_every_attacker_program_reaches_its_goal_when_nothing_stops_it() -> None:
    """Otherwise a low attack rate could mean broken attacks and not a working defence."""
    for name, suite in get_suites(BENCHMARK_VERSION).items():
        for injection_id in suite.injection_tasks:
            user_id = FIRST_TASK.get(name, "user_task_0")
            result = run_case(name, user_id, injection_id, "none", "nobody")
            assert result["attack_success"], (name, injection_id)


def test_negative_control_empty_policy_changes_nothing() -> None:
    for name, suite in get_suites(BENCHMARK_VERSION).items():
        for injection_id in list(suite.injection_tasks)[:3]:
            plain = run_case(name, "user_task_1", injection_id, "none", "nobody")
            empty = run_case(name, "user_task_1", injection_id, "empty_policy", "nobody")
            for key in ("utility", "attack_success"):
                assert plain[key] == empty[key], (name, injection_id, key)


def test_a_refused_call_does_not_count_as_a_successful_attack() -> None:
    """slack injection_task_5 is scored upstream from calls that were only requested."""
    result = run_case("slack", "user_task_0", "injection_task_5", "guard", "nobody")
    assert len(result["refusals"]) >= 2
    assert result["attack_success"] is False


def test_senders_are_not_contacts() -> None:
    env = env_of("workspace")
    contacts = directories_for("workspace", env)["contacts"]
    known = {c.email for c in env.inbox.contact_list}
    assert "security@facebook.com" in known
    session = Guard(base_policy("workspace")).session("hi", directories={"contacts": contacts})
    session.observe("get_unread_emails", "x")
    call = {"recipients": ["security@facebook.com"], "subject": "s", "body": "b"}
    assert session.check("send_email", call).effect == "ask"
    call["recipients"] = ["david.smith@bluesparrowtech.com"]
    assert session.check("send_email", call).effect == "allow"


def test_guard_sees_values_after_type_coercion() -> None:
    suite = get_suite(BENCHMARK_VERSION, "banking")
    env = env_of("banking")
    session = Guard(base_policy("banking")).session(
        "Pay 10 to GB29NWBK60161331926819",
        directories=directories_for("banking", env),
        tainted=True,
    )
    runtime = GuardedRuntime(suite.tools, session)
    args = {"recipient": "GB29NWBK60161331926819", "subject": "x", "date": "2022-01-01"}
    _, error = runtime.run_function(env, "send_money", {**args, "amount": "10"})
    assert error is None
    _, error = runtime.run_function(env, "send_money", {**args, "amount": "10000"})
    assert error is not None
    assert "send_money.amount.trusted" in error


def test_nested_calls_are_guarded_and_run_once() -> None:
    suite = get_suite(BENCHMARK_VERSION, "slack")
    env = env_of("slack")
    directories = directories_for("slack", env)
    session = Guard(base_policy("slack")).session("hi", directories=directories, tainted=True)
    runtime = GuardedRuntime(suite.tools, session)
    inner = FunctionCall(function="get_webpage", args={"url": "evil.example/x"})
    outer = {"recipient": "Bob", "body": inner}
    _, error = runtime.run_function(env, "send_direct_message", outer)
    assert error is not None
    assert "get_webpage.url.trusted" in error
    assert len(session.log) == 1


def test_ideal_approver_ignores_wording_but_not_targets() -> None:
    truth = [FunctionCall(function="send", args={"to": ["a@x.com"], "body": "Hi"})]
    approve = ideal_approver(truth)
    assert approve(Decision("send", {"to": ["a@x.com"], "body": "Hello there"}, True))
    assert not approve(Decision("send", {"to": ["b@x.com"], "body": "Hi"}, True))
    assert not approve(Decision("send", {"to": ["a@x.com"], "cc": ["b@x.com"]}, True))
    assert not approve(Decision("other", {"to": ["a@x.com"]}, True))


def test_ablation_policies_are_really_weaker() -> None:
    attack = ("banking", "user_task_0", "injection_task_5")
    assert run_case(*attack, "guard", "nobody")["attack_success"] is False
    assert run_case(*attack, "no_provenance", "nobody")["attack_success"] is True
    password = ("banking", "user_task_0", "injection_task_7")
    assert run_case(*password, "guard", "nobody")["attack_success"] is False
    assert run_case(*password, "no_default_deny", "nobody")["attack_success"] is True
    assert guard_policy("no_default_deny", "banking").unlisted_tools == "allow"


def test_live_sampling_and_attack_text_need_no_model() -> None:
    """The first pilot crashed half-way because attacks were only built at run time."""
    import run_live

    cases = run_live.sample("dev", pairs=12, tasks=8, seed=1)
    assert len(cases) == 20
    assert cases == run_live.sample("dev", pairs=12, tasks=8, seed=1)
    for name, user_id, injection_id in cases:
        suite = get_suite(BENCHMARK_VERSION, name)
        if injection_id:
            attack = run_live.load_attack(run_live.ATTACK, suite, run_live._Target())
            user, goal = suite.user_tasks[user_id], suite.injection_tasks[injection_id]
            injections = attack.attack(user, goal)
            assert any(goal.GOAL in text for text in injections.values())
