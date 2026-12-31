# 5. Simulate the earbuds and glasses

**Status:** accepted, December 2026. Replaces the part of [decision 3](0003-web-app-before-android.md) that left smart glasses out.

## Context

The assistant is meant for earbuds and smart glasses. Buying hardware is slow and expensive, and reviewers could not try it anyway.

## Decision

- Define one small `Device` interface for state and events. The rest of the app uses only that.
- Implement it with simulated devices that run in the browser, and label them as simulated.
- Simulate failures as well as normal use, because wearables lose connections and run flat.

## Consequences

- Anyone can try the interaction design with nothing to install.
- Failures can be repeated exactly in tests, which real hardware makes hard.
- This proves nothing about battery life, Bluetooth audio quality, fit or on-device speed.
- The interface may need to change when it meets a real device toolkit.
