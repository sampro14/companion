import { beforeEach, describe, expect, test, vi } from "vitest";

import type { Action, Message } from "@/lib/api/client";

import type { Recording } from "./recorder";
import { APPROVAL_WINDOW_MS, VoiceSession } from "./voice-session";

const action = { id: "a1", status: "pending" } as Action;
const audio = new Blob(["speech"]);
const flush = () => vi.advanceTimersByTimeAsync(0);

/** Speech and recording finish only when the test says so. */
function setUp() {
  const spoken: string[] = [];
  let endSpeech: (finished: boolean) => void = () => {};
  let endRecording: (recording: Recording) => void = () => {};
  const cancelRecording = vi.fn();
  const ports = {
    record: vi.fn(async () => ({
      result: new Promise<Recording>((resolve) => (endRecording = resolve)),
      finish: () => endRecording({ audio, speechEndedAt: performance.now() }),
      cancel: cancelRecording,
    })),
    send: vi.fn(async () => ({ text: "hi", reply: "Hello", action }) as Message),
    resolve: vi.fn(async (_: Action, verb: string) => ({
      ...action,
      status: verb === "approve" ? ("executed" as const) : ("rejected" as const),
    })),
    speak: vi.fn((text: string) => {
      spoken.push(text);
      let settle: (finished: boolean) => void = () => {};
      const finished = new Promise<boolean>((resolve) => (settle = resolve));
      endSpeech = settle;
      return { finished, stop: () => settle(false) };
    }),
    readOut: () => "DETAILS",
    readResult: (result: Action) => result.status,
  };
  const session = new VoiceSession(ports);
  const touch = async (gesture: "tap" | "double_tap" | "hold", device = "buds") => {
    session.onGesture(device, gesture);
    await flush();
  };
  return {
    ...ports,
    session,
    spoken,
    touch,
    cancelRecording,
    phase: () => session.getState().phase,
    async finishSpeech(finished = true) {
      endSpeech(finished);
      await flush();
    },
    async hearNothing() {
      endRecording({ audio: null, speechEndedAt: 0 });
      await flush();
    },
    /** Tap, talk, tap: the proposal is now being read out. */
    async talk() {
      await touch("tap");
      await touch("tap");
    },
  };
}

beforeEach(() => {
  vi.useFakeTimers();
  return () => vi.useRealTimers();
});

test("talk, hear the proposal, tap to approve, hear the result", async () => {
  const t = setUp();
  await t.touch("tap");
  expect(t.phase()).toBe("listening");
  await t.touch("tap");
  expect(t.phase()).toBe("reading");
  await t.finishSpeech();
  expect(t.phase()).toBe("awaiting_approval");
  expect(t.resolve).not.toHaveBeenCalled();
  await t.touch("tap");
  expect(t.resolve).toHaveBeenCalledExactlyOnceWith(action, "approve");
  expect(t.spoken).toEqual(["DETAILS", "Tap to approve, or hold to dismiss.", "executed"]);
  await t.finishSpeech();
  expect(t.phase()).toBe("idle");
});

describe("approval is safe", () => {
  test("a tap before everything was read out does not approve", async () => {
    const t = setUp();
    await t.talk();
    await t.touch("tap");
    expect(t.resolve).not.toHaveBeenCalled();
    expect(t.phase()).toBe("reading");
  });

  test("if it can't be read aloud, it can't be approved by touch", async () => {
    const t = setUp();
    await t.talk();
    await t.finishSpeech(false);
    expect(t.phase()).toBe("idle");
    expect(t.session.getState().notice).toMatch(/approve it in the chat/);
    expect(t.resolve).not.toHaveBeenCalled();
  });

  test.each(["reading", "awaiting_approval"])("losing the device while %s", async (phase) => {
    const t = setUp();
    await t.talk();
    if (phase === "awaiting_approval") await t.finishSpeech();
    expect(t.phase()).toBe(phase);
    t.session.onDeviceLost("buds");
    await flush();
    expect(t.phase()).toBe("idle");
    // The next tap starts a new recording. It must not approve the old proposal.
    await t.touch("tap");
    expect(t.phase()).toBe("listening");
    expect(t.resolve).not.toHaveBeenCalled();
  });

  test("another device cannot approve", async () => {
    const t = setUp();
    await t.talk();
    await t.finishSpeech();
    await t.touch("tap", "glasses");
    t.session.onDeviceLost("glasses");
    expect(t.phase()).toBe("awaiting_approval");
    expect(t.resolve).not.toHaveBeenCalled();
  });

  test("a late tap does not approve", async () => {
    const t = setUp();
    await t.talk();
    await t.finishSpeech();
    await vi.advanceTimersByTimeAsync(APPROVAL_WINDOW_MS);
    await t.touch("tap");
    expect(t.resolve).not.toHaveBeenCalled();
  });

  test("two quick taps approve once", async () => {
    const t = setUp();
    await t.talk();
    await t.finishSpeech();
    t.session.onGesture("buds", "tap");
    t.session.onGesture("buds", "tap");
    await flush();
    expect(t.resolve).toHaveBeenCalledOnce();
  });
});

test.each(["reading", "awaiting_approval"])("hold dismisses while %s", async (phase) => {
  const t = setUp();
  await t.talk();
  if (phase === "awaiting_approval") await t.finishSpeech();
  await t.touch("hold");
  expect(t.resolve).toHaveBeenCalledExactlyOnceWith(action, "reject");
});

test("double tap reads the proposal again, and approval waits for it", async () => {
  const t = setUp();
  await t.talk();
  await t.finishSpeech();
  await t.touch("double_tap");
  expect(t.phase()).toBe("reading");
  expect(t.spoken.filter((text) => text === "DETAILS")).toHaveLength(2);
});

test("a tap interrupts a spoken reply and listens again", async () => {
  const t = setUp();
  t.send.mockResolvedValue({ text: "hi", reply: "Hello", action: null } as Message);
  await t.talk();
  expect(t.phase()).toBe("speaking");
  await t.touch("tap");
  expect(t.phase()).toBe("listening");
  expect(t.record).toHaveBeenCalledTimes(2);
});

test("cancelling releases the microphone and sends nothing", async () => {
  const t = setUp();
  await t.touch("tap");
  await t.touch("hold");
  expect(t.cancelRecording).toHaveBeenCalled();
  expect(t.send).not.toHaveBeenCalled();
  expect(t.phase()).toBe("idle");
});

test("a reply that arrives after cancelling is not spoken", async () => {
  const t = setUp();
  let reply: (message: Message) => void = () => {};
  t.send.mockReturnValue(new Promise((resolve) => (reply = resolve)));
  await t.talk();
  await t.touch("hold");
  reply({ text: "hi", reply: "Hello", action } as Message);
  await flush();
  expect(t.spoken).toEqual([]);
  expect(t.phase()).toBe("idle");
});

test("silence is not sent", async () => {
  const t = setUp();
  await t.touch("tap");
  await t.hearNothing();
  expect(t.send).not.toHaveBeenCalled();
  expect(t.session.getState().notice).toBe("I didn't hear anything.");
});

test("a blocked microphone is explained", async () => {
  const t = setUp();
  t.record.mockRejectedValue(new DOMException("", "NotAllowedError"));
  await t.touch("tap");
  expect(t.session.getState()).toMatchObject({
    phase: "idle",
    notice: expect.stringMatching(/blocked/),
  });
});

test("a server error is spoken", async () => {
  const t = setUp();
  t.send.mockRejectedValue(new Error("Try again in a moment."));
  await t.talk();
  expect(t.spoken).toEqual(["Try again in a moment."]);
});
