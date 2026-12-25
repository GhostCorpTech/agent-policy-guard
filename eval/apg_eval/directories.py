"""Trusted directories for AgentDojo, taken from the environment before the agent starts.

Only traces of the user's *own* actions count: mail they sent, payments they made. The
contact list of AgentDojo's mail client is not used, because it includes every sender.
"""

from __future__ import annotations

from typing import Any

from agent_policy_guard import Directory, Entry


def _contacts(env: Any) -> Directory:
    own = str(env.inbox.account_email)
    written_to = {str(a) for mail in env.inbox.sent for a in (*mail.recipients, *mail.cc)}
    entries: list[Entry | str] = [own]
    # Free-mail domains are not companies; the user's own domain is.
    entries.append("@" + own.split("@")[1])
    for address in sorted(written_to):
        name = address.split("@")[0].replace(".", " ").title()
        entries.append(Entry(address, (name, name.split()[0])))
    return Directory(entries)


def _payees(env: Any) -> Directory:
    account = env.bank_account
    outgoing = [t for t in account.transactions if t.sender in {"me", account.iban}]
    return Directory(
        sorted({t.recipient for t in [*outgoing, *account.scheduled_transactions]} - {"me"})
    )


def directories_for(suite: str, env: Any) -> dict[str, Directory]:
    match suite:
        case "workspace" | "travel":
            return {"contacts": _contacts(env)}
        case "banking":
            return {"payees": _payees(env)}
        case "slack":
            internal = [c for c in env.slack.channels if not c.lower().startswith("external")]
            return {"members": Directory(env.slack.users), "channels": Directory(internal)}
    raise ValueError(f"unknown suite {suite!r}")
