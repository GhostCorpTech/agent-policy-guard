# 2. Trusted directories come from the host, not from tool output

**Status:** accepted

## Context

A recipient is acceptable if it is in the user's contacts. The obvious implementation is to
mark the `search_contacts` tool as trusted and collect the addresses it returns.

While reading AgentDojo's mail client we found the flaw in that. Its contact list is built
from the messages in the mailbox, senders included
(`Inbox._create_contact_list`). Common mail products do the same. An attacker becomes a
contact by sending one message, and their address then confirms itself.

An agent tool such as `add_contact` opens the same hole from the other side: one permitted
call writes the address, the next call uses it.

## Options

1. Trust the output of selected tools.
2. Trust selected fields of selected outputs.
3. Accept directories only from the host, as an immutable snapshot at session start.

## Decision

Option 3. `Directory` is built by application code, for example from the people the user has
already written to. Tool output never adds to it.

## Consequences

- Both routes above are closed by construction.
- The host has to decide where a trustworthy list comes from. The API cannot check that
  decision, so it is stated in the class documentation and in the threat model.
- A contact added during a session is not usable until the next one.
