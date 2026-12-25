# Roadmap

Known problems first, ideas after. Nothing here is promised.

## Gaps found by the evaluation

- **Repetition.** A confirmed payment can be made any number of times. Needs a counter per
  tool and per value (`max_calls`).
- **Right action, wrong object.** Identifiers such as `file_id` say nothing to a person or to
  the guard. A resolver could turn the id into a file name, which the request may confirm.
- **Words as values.** Short free text (`password`, `city`) is confirmed by any word of the
  request.
- **Stored instructions.** Files written in a tainted session are untrusted when read again,
  but a different agent may not know that.

## Ideas

- Run the adaptive attacks against a real model, with an attacker model that rewrites the
  letter after each failure ([AutoDojo](https://arxiv.org/abs/2606.15057)).
- [AgentDyn](https://arxiv.org/abs/2602.03117): 60 longer tasks where the instructions in
  third-party text are sometimes useful. A harder test for utility than AgentDojo.
- Adapters for MCP servers and for common agent frameworks.
- Session labels for confidentiality: "after reading payroll, no outgoing mail at all".
