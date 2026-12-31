# Companion

An assistant that captures what you promised, in English or Hinglish, and **never acts without asking**.

![A task that was approved, above a calendar change still waiting for approval](docs/images/approval.png)

Write "Ravi ko Friday tak proposal bhejna hai" and you get a card showing the exact task and due date. Approve it and it runs once. Change your mind and you can undo it.

## Why it's built this way

Language models misread people, and text they read can manipulate them. No prompt fully prevents that. So the model here has no way to act: it can only *propose* one of five typed actions, and separate server code runs the action after you approve it.

| Promise | What enforces it | How it's tested |
| --- | --- | --- |
| Nothing runs without approval | Proposers get no database access, and a Postgres constraint rejects an executed action with no approval time | A manipulated model, and raw SQL that tries to skip approval |
| It runs only once | The action and its status change commit together under a row lock | 20 approvals at the same moment create one task |
| What you see is what runs | Cards are drawn from the stored payload, and a trigger blocks changes to it | Raw SQL that tries to swap the payload |
| A retry never duplicates a request | Each message carries a client id with a unique constraint | 8 identical requests at once create one proposal |
| Newer changes aren't overwritten | A move runs only if the event is still where you last saw it | Two competing moves of one event |

## How it fits together

```mermaid
flowchart LR
    Web[Next.js web app] -->|message| API[FastAPI]
    API -->|text and calendar| P[Proposer: rules or Gemini]
    P -->|typed proposal| API
    API -->|store as pending| DB[(Postgres)]
    Web -->|approve| Gate[Approval gate]
    Gate -->|run once, log| DB
```

```
apps/
  api/                    FastAPI, SQLAlchemy, Alembic
    src/companion/
      actions/            Payload types, handlers and the approval gate
      assistant/          Proposers (rules, Gemini) and message handling
      identity/           Anonymous, isolated visitor sessions
      planner/            Tasks, events, reminders and drafts
      core/               Config, database, errors, logging
    migrations/
    tests/                unit/ and integration/ (real Postgres)
  web/                    Next.js, TypeScript, Tailwind
    src/features/         chat, actions, planner, session
    src/lib/api/          Client with types generated from the API schema
    e2e/                  Playwright, desktop and mobile
docs/decisions/           Why the main choices were made
```

## Run it

You need Docker. No API key is required.

```sh
make up      # http://localhost:3000
make down
```

To work on the code, you also need [uv](https://docs.astral.sh/uv/) and Node 24:

```sh
make setup
make dev-api   # one terminal
make dev-web   # another terminal
make check     # lint, types and tests
make e2e       # browser tests, with `make up` running
```

By default a small built-in parser handles common phrases. For open-ended language, copy `.env.example` to `.env`, set `COMPANION_PROPOSER=gemini` and add a key.

## Current limits

- The calendar is built in, with sample events. Google Calendar is not connected.
- Reminders are stored and listed, but nothing notifies you yet.
- The Gemini proposer is tested with simulated responses, not yet measured against the live model.
- There is no limit on new sessions per IP address. Add one at the host or proxy before a public launch.

## Next

1. Memory: facts with a source and date that you can edit and delete
2. Published evaluation results for Hinglish understanding, recall and planted instructions
3. Voice and camera
4. Public demo
