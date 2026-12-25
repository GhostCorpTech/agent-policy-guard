# 3. The open demo mode replays the whole program on every request

**Status:** accepted

## Context

In the open mode a visitor plays the compromised model and adds tool calls one by one. The
mode has no access key, so anyone can use it, including scripts. State has to live
somewhere: later calls see the effects of earlier ones, and taint is part of the session.

## Options

1. Server-side sessions with an id, a lifetime, a cap and eviction.
2. State in a signed token that travels with the client.
3. No state: the client sends the full list of calls, the server replays it.

## Decision

Option 3. A program is at most 8 calls and a replay takes about a millisecond.

## Consequences

- Nothing to exhaust, expire or leak between visitors.
- A finding is reproducible: the request body *is* the report.
- The confirmation switch is part of the program, so "what if the user had clicked yes" is
  one checkbox and not another branch of session state.
- This does not work for the live mode, where steps come from a paid model.
