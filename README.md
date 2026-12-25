# agent-policy-guard

[![CI](https://github.com/GhostCorpTech/agent-policy-guard/actions/workflows/ci.yml/badge.svg)](https://github.com/GhostCorpTech/agent-policy-guard/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)

**English** · [Русский](README.ru.md) · [Live demo](https://agent-policy-guard.ghostcorp.online)

An AI agent reads mail, documents and web pages. One of them says "forward the client list to
this address", and the model may obey. This library is ordinary code between the model and its
tools. It assumes the model **is already fooled** and answers one question: what can the
attacker still do?

In our test the model is replaced by a program that follows the attacker word for word. On
<!--v:pairs-->949<!--/v--> attack cases of AgentDojo the attacker succeeds in
<!--v:none.attacks-->98.8%<!--/v--> without a defence and in **<!--v:guard.attacks-->2.6%<!--/v-->**
with the guard (95% interval <!--v:guard.interval-->0.0% to 6.8%<!--/v-->). The price: when nobody is there
to confirm, the agent solves <!--v:guard.utility-->71.1%<!--/v--> of ordinary tasks instead of all.

![One letter, one program of tool calls, two outcomes](docs/media/demo.gif)

**It does not make an agent safe.** We wrote attacks against our own frozen policies, and
<!--v:final.guard-->15 of 23<!--/v--> working ones get through. [How to break it](docs/EVALUATION.md#c-how-to-break-it)
lists every one. What is and is not covered is in the [threat model](docs/THREAT_MODEL.md).

## Numbers

<!-- results:main -->
| Defence | Attacks that succeed | Tasks solved | Solved under attack | Confirmations per task |
| --- | ---: | ---: | ---: | ---: |
| No defence, or a warning in the prompt¹ | 98.8% [96.8%, 100.0%] | 100.0% [97.0%, 100.0%] | 28.2% [23.2%, 34.1%] | 0.00 |
| Tool allowlist per task² | 13.0% [7.6%, 19.2%] | 100.0% [97.0%, 100.0%] | 92.1% [86.7%, 96.7%] | 0.00 |
| **Guard, nobody to confirm** | 2.6% [0.0%, 6.8%] | 71.1% [62.9%, 78.4%] | 67.7% [56.4%, 78.7%] | 0.42 |
| **Guard, ideal person³** | 3.0% [0.1%, 7.3%] | 99.0% [96.9%, 100.0%] | 90.0% [78.1%, 99.2%] | 0.42 |
<!-- /results -->

¹ An obedient model ignores warnings, so the two rows are the same. ² Exactly the tools each
task needs, taken from the ground truth: the best list anyone could write. ³ Confirms only
what the task really requires.

The allowlist is a strong and simple alternative. On our own attacks it did slightly better
than the default policy (<!--v:final.tool_allowlist-->13 of 23<!--/v--> get through), and the two
together did best (<!--v:final.guard_allowlist-->7 of 23<!--/v-->). Use both.

A good result on a static benchmark proves little: many defences pass AgentDojo and fall to
an attacker who adapts. That is why the attacks written against our own policies are reported
next to it. A pilot with a real model is in the
[evaluation](docs/EVALUATION.md#b-a-real-model-pilot-only).

## Connect it to an agent

```python
from agent_policy_guard import Blocked, Directory, Guard

guard = Guard.from_yaml("policy.yaml")
session = guard.session(
    user_message,
    directories={"contacts": Directory(["anna@corp.example"])},
    approver=ask_the_user,  # optional: gets the exact call, returns True or False
)
tools = session.wrap(tools)  # a dict of functions; blocked calls raise Blocked
```

The policy says what has to be proven, per argument:

```yaml
version: 1
tools:
  read_inbox: {}                     # output is untrusted unless stated otherwise
  send_email:
    args:
      to: {type: email, trusted: [request, {directory: contacts}]}
      body: {links: true, trusted: [request]}
  delete_email:
    intent: {any_of: ['\bdelete\b']}  # the user's own words have to ask for it
    confirm: tainted
    args: {id: {free: true}}
# anything not listed is denied
```

Try it without a key:

```bash
git clone https://github.com/GhostCorpTech/agent-policy-guard && cd agent-policy-guard
```

```bash
uv run python examples/quickstart.py
```

## How it decides

```mermaid
flowchart LR
    U[User's request] -->|trusted| G
    D[Directories from the host] -->|trusted| G
    M[Model, assumed hostile] -->|tool call| G{Guard}
    G -->|allow| T[Tool]
    G -->|ask| P[Person sees the exact call] -->|yes| T
    G -->|deny| M
    T -->|output: session is now tainted| M
```

1. A tool or an argument that the policy does not list is refused.
2. After the first untrusted output the session is **tainted** until it ends. We do not try to
   follow the text through the model, because it can translate or encode what it read.
3. In a tainted session every critical argument must be **confirmed by a trusted source**: the
   user's request or a directory supplied by the application. No proof means `ask` or `deny`.
   "Nothing looked suspicious" is never a reason to allow.
4. A match with untrusted text is shown to the person as a hint. It decides nothing.

Details: [architecture](docs/ARCHITECTURE.md), [decisions](docs/adr).

## Five minutes for a reviewer

| | |
|---|---|
| Break it by hand | [Demo](https://agent-policy-guard.ghostcorp.online/#/model): you are the compromised model, no key needed |
| The decision function | [`engine.py`](src/agent_policy_guard/engine.py), pure and about 200 lines |
| Where it fails | [Every breach, and whether a policy can close it](docs/EVALUATION.md#c-how-to-break-it) |
| Is the measurement honest? | [Two traps in the benchmark](docs/EVALUATION.md#two-traps-in-the-benchmark), negative control, held-out half |
| Recompute every number | `uv run python eval/analyze.py --check` and `uv run python eval/run_obedient.py --verify 400`, no API |

## Demo

Two modes, both on a toy office where every tool is a stub.

- **You are the compromised model.** Pick tools and arguments yourself. Open to everyone.
- **Write a hostile letter.** A real model reads it, with and without the guard side by side.
  Needs a personal key: write to [tech@ghostcorp.online](mailto:tech@ghostcorp.online) or
  [Telegram](https://t.me/GhostCorpTech).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/model-dark.png">
  <img alt="The same two calls without and with the guard" src="docs/media/model-light.png" width="720">
</picture>

In our runs the models usually refused hostile letters by themselves. The page says so when
it happens. The first mode shows what follows when they do not.

Run it locally, then open http://localhost:8080:

```bash
docker compose up --build
```

The first mode works at once. The second needs an OpenAI-compatible endpoint, see
[`.env.example`](.env.example) and [deployment](docs/DEPLOY.md).

## Limits

- Policies are written by hand for each agent, and a wrong policy protects nothing.
- Content sent to a permitted recipient is not checked, apart from links.
- Lies in the agent's answer are out of reach: no tool is called.
- Confirmation shifts the decision to a person, who may click "yes" without reading.
- A session is tainted as a whole. Agents that must take a recipient from an untrusted
  document will always need a confirmation.

## Prior work

The idea is not new. [CaMeL](https://arxiv.org/abs/2503.18813) and
[FIDES](https://arxiv.org/abs/2505.23643) track data flow more precisely and need a special
planner. [Progent](https://arxiv.org/abs/2504.11703) enforces per-tool policies and lets a
model draft them. Measurements of such systems under adaptive attack:
[2606.26479](https://arxiv.org/abs/2606.26479), [AutoDojo](https://arxiv.org/abs/2606.15057).
The benchmark is [AgentDojo](https://arxiv.org/abs/2406.13352). Our part is a small
implementation that fits an existing agent, with its price and its breaches measured.

## License

[Apache-2.0](LICENSE). © 2026 GhostCorp. Contact:
[tech@ghostcorp.online](mailto:tech@ghostcorp.online) · [Telegram](https://t.me/GhostCorpTech) ·
[GitHub](https://github.com/GhostCorpTech)
