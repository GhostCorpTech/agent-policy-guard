# 1. Taint the whole session, not individual values

**Status:** accepted

## Context

Once a model has read a hostile mail, every later argument may be influenced by it. The
question is how finely we track that influence.

## Options

1. **Value-level tracking through an interpreter.** CaMeL
   ([2503.18813](https://arxiv.org/abs/2503.18813)) turns the request into a program and
   carries capabilities on each value. FIDES
   ([2505.23643](https://arxiv.org/abs/2505.23643)) attaches confidentiality and integrity
   labels to messages and variables and can hide values from the model. This is the most
   precise option, and it changes how the agent is built: the planner has to produce a program or
   work with hidden variables.
2. **String matching.** Mark a value as untrusted if it appears in untrusted text. Simple,
   and wrong as a boundary: the model can translate, split or encode what it read, and the
   match disappears.
3. **One switch per session.** After the first untrusted output everything the model
   produces is suspect, and a critical argument needs positive confirmation from a trusted
   source.

## Decision

Option 3. String matching survives only as the `seen_in` hint for the person who confirms.

## Consequences

- Works with any agent loop that calls tools, without changing the planner.
- Nothing the model does to a string can turn a refusal into a permission.
- Tasks that legitimately take a recipient or an amount *from* untrusted data ("pay the
  attached bill") cannot be completed without a confirmation. This is the price, and the
  evaluation reports it as lost utility.
