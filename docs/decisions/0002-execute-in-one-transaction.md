# 2. Execute in the same transaction as the status change

**Status:** accepted, December 2026. [Decision 4](0004-sync-google-from-the-event-row.md) covers Google Calendar.

## Context

An approval can arrive twice: a double tap, a retry or two open tabs. A crash can also happen between doing the work and recording it.

## Decision

Approval locks the action's row, runs the handler and records the result in one Postgres transaction. A second approval waits for the lock, then returns the first result.

Handlers write only to our own database. They never call another service.

## Consequences

- An action takes effect once or not at all.
- Anything outside our database has to happen afterwards, from saved state.
