# 7. One agent in a bounded loop, with rules in code

**Status:** accepted, December 2026

## Context

People ask for several things at once: "Ravi ko Friday tak proposal bhejna hai, aur Monday ko call rakho". Handling that means splitting the request, looking at the calendar and working around clashes. A group of cooperating agents could do it, but every extra model call adds seconds before a spoken reply, and a place where a detail can be lost.

## Decision

- One model works in a loop of at most four rounds. It can look at a day, list open tasks and propose up to five actions. None of these change anything.
- Code, not the model, decides whether a proposal fits. It refuses past times and clashes, and returns the nearest free times for the model to use.
- Proposals that fit are kept while the refused ones are retried. If the model becomes unavailable midway, the kept ones are still shown.
- The loop ends as soon as everything fits, so a simple request still takes one model call.
- A clash is allowed only when the user asked for it, and the card then names what it overlaps.
- Steps such as "3:00 pm clashes with Design review" are written by the server from what it found, never by the model.
- Each proposal is approved, logged and undone separately. "Approve all" sends one approval per card. By voice, each one is read out and needs its own touch.
- The last few turns are sent along, so "Monday" can answer "Which day?".

## Consequences

- Clash checks can be tested without a model, and hold for any model.
- Free times are checked when proposing. If something else is booked before approval, the event can still overlap.
- Correcting a proposal that is still waiting creates a new card. The old one stays until it is dismissed or expires.
- Several proposals by voice take a while to hear. That is the price of never approving something unheard.
