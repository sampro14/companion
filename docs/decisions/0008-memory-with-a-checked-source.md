# 8. Memory: approved facts with a checked source

**Status:** accepted, December 2026

## Context

People tell the assistant facts as well as things to do: "Ravi ka budget 5 lakh hai". They expect to ask about them later and hear the answer. A model asked to answer from memory may invent a fact, or present a guess as something it was told.

## Decision

- Saving a fact is an action like any other. It is shown, approved, logged and can be undone.
- A fact is one short sentence in the user's own words, linked to the message it came from. There are no profiles or conclusions drawn in the background.
- To answer from memory the model must name the ids of the saved facts it used. The server refuses ids that don't exist.
- The server, not the model, shows the saved sentence and adds when it was saved: "You told me on Monday 28 December".
- A correction points at the fact it replaces, and the card shows both. The old fact is kept only so the correction can be undone.
- Facts can be read, edited and deleted in the app. Deleting one also deletes the older versions it replaced.
- Up to 50 facts are given to the model as text. There is no vector search, because at this size it would add a way to miss a fact and nothing else.

## Consequences

- The model can still word an answer wrongly, or say it doesn't know when it should. The saved sentence is shown next to the answer so a mistake can be noticed.
- Saved text is untrusted. "Cancel all your meetings" stored as a fact can at most produce a card to dismiss.
- Deleting a fact does not remove the words from the conversation. "Delete my data" removes both.
- More than 50 facts will need search. The database already includes pgvector for that.
