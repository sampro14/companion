# 3. A web app before an Android app

**Status:** accepted, December 2026. Replaces an earlier plan for an Android app.

## Context

The original plan was a Kotlin app with voice first. This is now a portfolio project, and reviewers are more likely to open a link than install an APK.

## Decision

Build a responsive web app, finish the approval gate before voice, and leave smart glasses out. Give each visitor an anonymous, isolated session that expires, instead of sign-up.

## Consequences

- Anyone can try the core idea in under a minute.
- Listening with the screen off is not practical in a browser. It would need a native app on the same API.
