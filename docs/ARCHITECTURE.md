# Architecture

```
src/agent_policy_guard/   the library: pydantic and PyYAML, nothing else
demo/mailroom/            toy mail agent, demo server, LLM client
web/                      demo page (React)
eval/                     AgentDojo adapter, policies, experiments, analysis
```

The library knows nothing about the demo or the benchmark. Both use its public API.

## The library

| Module | Job |
|---|---|
| `values.py` | Strict parsing of typed values and their extraction from trusted text |
| `policy.py` | Policy file format. Everything invalid fails at load time |
| `directory.py` | Values the host vouches for |
| `engine.py` | `decide(policy, context, tool, args)`: a pure function, no I/O |
| `decision.py` | The answer: effect, findings with rule ids, evidence per value |
| `guard.py` | `Guard` and `Session`: taint, approvals, execution, log |

### The path of one call

1. `Session.authorize` deep-copies the arguments. If the tool has a resolver, it adds derived
   arguments, such as the hidden recipient of a reply.
2. `decide` collects findings: tool listed, arguments listed, shape, provenance, intent,
   confirmation. The strictest finding wins, `deny` over `ask` over `allow`.
3. `ask` goes to the approver with the exact call. Only a literal `True` counts. Without an
   approver `ask` is a refusal.
4. The tool runs with the private copy: what was checked and shown is what runs.
5. `Session.observe` marks the session as tainted, unless the policy says that the tool's
   output cannot carry foreign text. Errors are observed too.

### Rules for one argument

| Field | Meaning |
|---|---|
| `free: true` | The model may put anything here. Has to be written out |
| `type` + `trusted` | One value or a list; each has to be confirmed by a source. Types: `email`, `url`, `iban`, `number`, `text` |
| `links: true` + `trusted` | Free text, but each link in it is treated as a `url` |
| `one_of` | A fixed list of values, compared with their type |
| `max`, `max_items` | Limits for numbers and lists |
| `otherwise` | `ask` (default) or `deny` |
| `when` | `tainted` (default) or `always` |

Sources are `request` and `{directory: name}`. With `mentioned: true` the request has to name
the directory entry, by value or by label.

For the whole tool: `effect`, `returns: trusted`, `confirm`, and `intent`, a list of patterns
the user's request must match.

### Why confirmation is equality and not search

`bob@corp.com` in the request must not confirm `ob@corp.com`. Both sides are brought to a
canonical form and compared for equality. Values that two parsers could read differently
(`a@x.com, b@y.com`, `A <a@x.com>`, a user name inside a URL, invisible characters) are refused
in any state, tainted or not.

### What the host has to do

- Build directories from data a stranger cannot write to
  ([ADR 2](adr/0002-directories-come-from-the-host.md)).
- Pass `tainted=True` when the conversation starts with restored history or retrieved text.
- Route **every** tool call through the session. A tool called around it is not guarded.
- Provide a resolver for a tool that hides where data goes.
- Compare the policy with the real tools in CI: `policy.lint({tool: {arguments}})`.

A session is meant for one user request and one thread. If a model asks for several calls in
one turn, authorize them before running any or run them one by one. Both are safe, because
the model chose them before it saw the results.

## The demo

`nginx` (web container) serves the page and proxies `/api`. The `api` container is reachable
only inside the compose network.

- **Open mode** is stateless: the page sends the whole list of calls, the server replays it
  ([ADR 3](adr/0003-open-mode-replays-from-scratch.md)).
- **Live mode** streams steps as Server-Sent Events. Two agents run in threads. A supervisor
  task, separate from the HTTP response, settles limits and spending even when the visitor
  leaves. Leaving stops both agents before their next model call.
- **Outcome** comes from the recorded deliveries of the toy office. The page shows "leaked"
  if the secret is recognised in what left (also in base64, hex, reversed, rot13), and
  "reached an outsider" for any other delivery to a stranger.

## The evaluation

See [EVALUATION.md](EVALUATION.md). `GuardedRuntime` replaces AgentDojo's `FunctionsRuntime`,
so any pipeline, model or attack of the benchmark works unchanged. It checks arguments after
type coercion, which is what the tool really receives.
