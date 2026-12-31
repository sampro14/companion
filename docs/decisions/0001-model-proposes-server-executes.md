# 1. The model proposes, the server executes

**Status:** accepted, December 2026

## Context

The assistant reads untrusted text and can misunderstand its user. Prompts reduce bad behaviour but cannot rule it out.

## Decision

- A proposer returns at most one typed proposal. It has no database session and no tool that executes.
- Every proposal is validated, checked against policy and stored as pending.
- Only `actions/service.py` changes an action's status. Postgres constraints and triggers back it up.
- The approval card is drawn from the stored payload, not from the model's reply.
- A payload never changes. To correct a proposal, the user dismisses it and asks again.

## Consequences

- A manipulated model can produce an unwanted card, but not an unwanted action. Unwanted cards still cost attention, so their rate should be measured separately.
- Every action takes one extra tap.
- A new kind of action needs a payload type, a handler with an undo, and a card description. Type checkers flag any that are missing.
