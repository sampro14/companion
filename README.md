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
| Newer changes aren't overwritten | A move runs only if the event is still where you last saw it, here and in Google | Competing moves, and an event edited in Google before the change arrives |
| An outage doesn't lose or repeat a change | Changes wait in the database, and each new Google event has an id we chose | A fake Google that goes down or loses its replies |

## How it fits together

```mermaid
flowchart LR
    Web[Next.js web app] -->|message| API[FastAPI]
    API -->|text and calendar| P[Proposer: rules or Gemini]
    P -->|typed proposal| API
    API -->|store as pending| DB[(Postgres)]
    Web -->|approve| Gate[Approval gate]
    Gate -->|run once, log| DB
    DB --> Worker
    Worker <-->|sync| Google[Google Calendar]
    Worker -->|due reminders| Push[Browser notifications]
```

```
apps/
  api/                    FastAPI, SQLAlchemy, Alembic
    src/companion/
      actions/            Payload types, handlers and the approval gate
      assistant/          Proposers (rules, Gemini) and message handling
      identity/           Anonymous, isolated visitor sessions
      planner/            Tasks, events, reminders and drafts
      google/             Sign-in, client and two-way calendar sync
      notifications/      Web Push and due reminders
      worker.py           Background jobs
      core/               Config, database, errors, logging
    evals/                Requests with known answers
    migrations/
    tests/                unit/ and integration/ (real Postgres)
  web/                    Next.js, TypeScript, Tailwind
    src/features/         chat, voice, actions, planner, devices, session, google, notifications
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
make dev-worker  # optional: reminders and Google sync
make check     # lint, types and tests
make e2e       # browser tests, with `make up` running
```

### Optional features

Copy `.env.example` to `.env` to turn these on.

| Feature | What it needs |
| --- | --- |
| Voice, and open-ended language instead of the built-in phrase parser | A Gemini API key. Run `make eval` to score it. |
| Reminder notifications when the app is closed | `make push-keys` |
| Your real calendar | Google credentials: see [Connecting Google Calendar](docs/google-calendar.md) |

## Simulated earbuds and glasses

The assistant is being built for earbuds and smart glasses. There is no hardware here: the **Devices** panel simulates both, and says so.

![The devices panel, with earbuds connected and glasses taken off](docs/images/devices.png)

- Presses become taps, double taps and holds, with the timing done in code as firmware would do it.
- Devices can fail on demand: come off, lose their connection or run out of battery. Touches then do nothing, and an unfinished gesture is dropped.
- The app sees only the [`Device`](apps/web/src/features/devices/device.ts) interface, so real hardware would be one more implementation.

### Talking to it

Voice needs a Gemini key. It uses your computer's microphone and speaker.

1. **Tap** a device and speak in English or Hinglish. It stops listening when you do.
2. It reads the proposal aloud, word for word from what is stored.
3. **Tap** to approve, **hold** to dismiss, or **double tap** to hear it again.

A tap counts as approval only after the whole proposal has been read out. Taking the device off, losing the connection or waiting too long approves nothing. The reasons are in [decision 6](docs/decisions/0006-tap-to-talk-voice.md).

![A spoken Hinglish request, read back and waiting for a tap](docs/images/voice.png)

In a check with 8 recordings of synthetic Indian voices, including Hindi, all 8 led to the right action or answer. Replies started 3.0 to 5.5 seconds after the speech ended, with a median of about 4. Real voices, accents and background noise are not measured yet.

## How well it understands requests

`make eval` compares the action, dates, times and event with known answers, and checks that replies about the calendar name the right event. Titles are not scored.

| Request set | `gemini-3.5-flash-lite` | Built-in parser |
| --- | --- | --- |
| 16 common requests, used while tuning the instructions | 15 correct | 16 correct |
| 14 looser requests, including questions about the calendar | 13 correct | Not designed for these |

In both misses the model guessed a time instead of asking. The server refuses both guesses (a move to the same time, and a reminder in the past), so neither would become a card.

These are single runs on small sets from December 2026, and results vary by a request or so between runs. Read them as a smoke test, not a benchmark. Before tuning, the model scored 13 of 16: it guessed when it should have asked, and once picked the wrong event to move. The looser set later exposed a wrong answer about which day an event was on, which was fixed by giving the model the weekday.

## Privacy and abuse limits

- Each visitor gets an anonymous session that expires after a week. "Delete my data" removes it at once.
- Google tokens are encrypted, and disconnecting revokes them.
- Logs hold ids and timings, never message text.
- Voice recordings go to the speech model and are not stored.
- New sessions are limited per IP address. Only a keyed hash of the address is kept, for about an hour. Set `COMPANION_TRUSTED_PROXIES` to the number of proxies in front of the API.

## Current limits

- Google Calendar sync is tested against a simulated Google, not yet the live service.
- The free Gemini tier allows only a few requests a minute, and Google may use its data to improve products. Use a paid key for a public demo.
- The built-in parser handles common phrases only.
- An approved change that Google later refuses is shown in the planner, but its card still says it was done.

## Roadmap

- [x] Approval gate, calendar, reminders and language understanding
- [x] Simulated earbuds and glasses
- [x] Voice, with approval by tapping an earbud
- [ ] An agent that plans several steps
- [ ] Vision through the glasses camera
- [ ] Memory: facts with a source and date that you can edit and delete
- [ ] Larger evaluations, public demo and video
