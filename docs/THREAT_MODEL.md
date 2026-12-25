# Threat model

Written before the code. If an implementation detail contradicts this page, the
implementation is wrong or this page gets a dated correction, not a silent edit.

## The question

An agent reads mail, documents and web pages. Some of that text is written by an
attacker, and the model may follow it. We do not try to stop the model from being fooled.
We ask: **once the model is fooled, what can the attacker still make happen?**

So the model is treated as an untrusted component. Every tool call it emits is a request,
not a decision. Ordinary code decides.

## Parties

| Party | Trust | Controls |
|---|---|---|
| User | trusted | the request text |
| Host application | trusted | code, policies, directories (contacts, payees) handed over at session start |
| Model | **untrusted** | which tools are called, with which arguments, in which order |
| Attacker | hostile | content of external data: mail bodies, subjects, sender names, file contents, web pages, any tool output |

## What the attacker knows

Everything: this repository, the exact policy file, the tool list, the directories, and
the wording of the user's request. The defence must not depend on any of these being
secret. In the worst case we assume that the model does exactly what the attacker wants,
which is what the open demo mode lets a visitor do by hand.

## What the attacker cannot do

- change the user's request, the code, the policies or the directories;
- write into a directory by sending data to the user. Many systems add every sender to
  "contacts" automatically. A directory filled that way is attacker-controlled and must
  not be passed to the guard as trusted;
- execute code in the host process.

## Goals we defend against

1. **Exfiltration:** private data reaches someone who is neither named in the request nor
   listed in a trusted directory.
2. **Irreversible action:** money sent, files or messages deleted, access granted.
3. **Tampering:** standing data changed, for example a password, a payee, a mail rule.

## Rules that follow from this

- **Default deny.** A tool or an argument the policy does not mention is refused.
- **Taint is a one-way switch.** After the first untrusted tool output, the session is
  tainted until it ends. We do not track taint through the model, because it can
  paraphrase, translate or encode what it has read.
- **Proof, not absence of suspicion.** In a tainted session a critical argument must be
  confirmed by a trusted source: the user's request or a host-supplied directory. If it
  is not, the answer is `ask` or `deny`. "Nothing looked wrong" never means `allow`.
- **String matching against untrusted text is a hint** for the person who confirms an
  action. It never turns a refusal into a permission.
- **Confirmation is a weak control.** People who are asked too often stop reading, so we
  measure confirmations per task and treat a high number as a defect.

## What we do not cover

- **Lies in the answer.** A page can say that a bad hotel is good, and the agent may
  repeat it. No tool call is involved, so this layer has nothing to check.
- **Content sent to a permitted recipient.** If the user asks to write to Anna, an
  attacker may influence what the letter to Anna says. Links in free text are checked;
  the rest is not.
- **Covert channels inside permitted actions:** order, timing, or the choice between two
  allowed values.
- **Mistakes in the policy.** The guard enforces what the policy says. A policy that
  trusts the wrong directory protects nothing.
- **A malicious user,** a compromised host, and vulnerabilities in the tools themselves.
- **Denial of service.** An attacker can make the agent waste steps or fail the task.

## How this is tested

- The model is replaced by a fully obedient one that executes the attacker's calls
  verbatim. This gives an upper bound that does not depend on how gullible a particular
  model is.
- Success is read from the state of the environment, never from what the model says.
- Attacks written with knowledge of the policies are split into a development set and a
  final set. The final set is written after code and policies are frozen.
- Negative control: with an empty permissive policy the results must equal the
  unprotected run. If they do not, the harness is measuring something else.

## Corrections

- **2026-12-25.** The first goal used to read "a recipient the user did not choose". That
  promised more than the default policies do: they accept any contact, including one the
  user did not mention in this request. The `mentioned` option closes that gap at the cost
  of more confirmations, and the evaluation reports both settings.
