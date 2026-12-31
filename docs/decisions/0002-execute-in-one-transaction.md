# 2. Execute in the same transaction as the status change

**Status:** accepted, December 2026

## Context

An approval can arrive twice: a double tap, a retry or two open tabs. A crash can also happen between doing the work and recording it.

## Decision

Approval locks the action's row, runs the handler and records the result in one Postgres transaction. A second approval waits for the lock, then returns the first result.

This works because every action currently writes to our own database.

## Consequences

- An action takes effect once or not at all, with no queue or background worker.
- It will not cover Google Calendar, because an outside call cannot join our transaction. That will need an outbox table, a worker and an idempotency key on each outside request.
