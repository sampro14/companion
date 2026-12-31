# 4. Sync Google Calendar from the event row

**Status:** accepted, December 2026

## Context

A call to Google can't be part of our database transaction. Google may be down, may apply a change and lose the reply, or may hold a newer version of the event than we do.

## Decision

- Approval changes our copy of the event and marks it `pending`, in one transaction. A worker then sends the event's current state to Google.
- There is no separate queue of operations. If an event changes twice before it is sent, only the final state matters.
- We choose the Google event id when we create an event. Sending it twice gets a conflict, not a duplicate.
- Moves and deletes carry the last version tag we saw (`If-Match`). If someone changed the event since, Google refuses, its version is restored here and the event is marked `failed`.
- One worker acts at a time, held by a Postgres advisory lock. Others wait as standbys.

## Consequences

- An outage delays a change but does not lose it.
- For a few seconds an approved change is visible here and not in Google. The interface says "Saving to Google…".
- An approved change can still be refused later. The planner shows this, but the action itself stays "executed".
