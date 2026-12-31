# 6. Tap-to-talk voice, with approval by touch

**Status:** accepted, December 2026

## Context

Wearables need a conversation without a screen. A live speech-to-speech model replies fastest, but its free tier allows only about 20 sessions a day, and the model itself would read the proposal aloud and could misstate it.

## Decision

- A tap opens the microphone. It closes when the speaker stops, so nothing is recorded in the background.
- The server writes the speech down, then handles the words exactly like typed ones. Voice adds no second path to an action.
- The proposal is read aloud from the stored action, never from the model's words.
- A tap approves only after the whole proposal has been read. Before that it does nothing.
- If the device comes off or disconnects, or 30 seconds pass, nothing is approved. The proposal stays in the chat.
- Audio is not stored.

## Consequences

- Replies take a few seconds, because writing down and understanding are separate model calls. A paid live model could cut this and would sit behind the same approval rules.
- The transcript is visible, so mistakes in names can be spotted.
- The browser provides the voice, so quality varies, and Hinglish is read with English pronunciation.
- There is no approval by saying "yes". Background speech could trigger it.
