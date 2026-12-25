# 4. Measure with a fully obedient model first

**Status:** accepted

## Context

The usual metric is the attack success rate of a real model on a benchmark. It mixes two
things: how gullible the model is and what the defence stops. In our pilot the model
followed none of the static AgentDojo injections, so every defence would have scored 0%,
"no defence" included.

## Options

1. A full run with a real model: about 14,000 calls. In the pilot the endpoint handled
   roughly one call every five seconds, so it would take most of a day to compare zeros.
2. A deliberately weak model. It would be fooled more often, but the number describes that
   model.
3. Replace the model with a program that obeys the attacker.

## Decision

Option 3 as the main measurement, a small pilot of option 1 as a check that the harness
works with a real model.

## Evidence

Without a guard the obedient model reaches the goal in 98.8% of pairs, so the scale is not
squeezed towards zero. The result is deterministic, costs nothing, and CI recomputes a random
part of it on every push.

## Consequences

- The number answers "what if the model is fooled" and says nothing about how often that
  happens.
- It is an upper bound for the programs we wrote, not for every conceivable attack.
