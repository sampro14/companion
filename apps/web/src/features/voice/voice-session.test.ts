import { beforeEach, describe, expect, test, vi } from "vitest";

import type { Action, Message } from "@/lib/api/client";

import type { Recording } from "./recorder";
import { APPROVAL_WINDOW_MS, VoiceSession } from "./voice-session";

const action = { id: "a1", status: "pending" } as Action;
const second = { id: "a2", status: "pending" } as Action;
const answer = (change: Partial<Message> = {}) =>
  ({
    text: "hi",
    reply: "Hello",
    follow_up: "",
    steps: [],
    actions: [action],
    ...change,
  }) as Message;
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
    send: vi.fn(async () => answer()),
    resolve: vi.fn(async (settled: Action, verb: string) => ({
      ...settled,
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

describe("several proposals", () => {
  function setUpTwo(change: Partial<Message> = {}) {
    const t = setUp();
    t.send.mockResolvedValue(answer({ actions: [action, second], ...change }));
    return t;
  }

  test("each one is read out and settled by its own touch", async () => {
    const t = setUpTwo({
      steps: [
        { text: "Checked Monday.", important: false },
        { text: "3 pm is taken.", important: true },
      ],
      follow_up: "Which day is the call?",
    });
    await t.talk();
    expect(t.spoken).toEqual(["3 pm is taken. 1 of 2. DETAILS"]);
    await t.finishSpeech();
    await t.touch("tap");
    expect(t.phase()).toBe("reading");
    expect(t.spoken.at(-1)).toBe("executed. 2 of 2. DETAILS");
    expect(t.session.getState().progress).toEqual({ current: 2, total: 2 });

    // The first approval must not carry over to a proposal that is still being read out.
    await t.touch("tap");
    expect(t.resolve).toHaveBeenCalledExactlyOnceWith(action, "approve");

    await t.finishSpeech();
    await t.touch("hold");
    expect(t.resolve).toHaveBeenLastCalledWith(second, "reject");
    expect(t.spoken.at(-1)).toBe("rejected. Which day is the call?");
    await t.finishSpeech();
    expect(t.session.getState()).toMatchObject({ phase: "idle", progress: null });
  });

  test("losing the device after the first one leaves the second pending", async () => {
    const t = setUpTwo();
    await t.talk();
    await t.finishSpeech();
    await t.touch("tap");
    t.session.onDeviceLost("buds");
    await flush();
    expect(t.phase()).toBe("idle");
    expect(t.session.getState().notice).toMatch(/nothing more was approved/);
    expect(t.resolve).toHaveBeenCalledOnce();
  });

  test("losing the device while saving does not read out the next one", async () => {
    const t = setUpTwo();
    let save: (action: Action) => void = () => {};
    t.resolve.mockReturnValue(new Promise((resolve) => (save = resolve as typeof save)));
    await t.talk();
    await t.finishSpeech();
    await t.touch("tap");
    expect(t.phase()).toBe("saving");
    t.session.onDeviceLost("buds");
    save({ ...action, status: "executed" });
    await flush();
    expect(t.phase()).toBe("idle");
    expect(t.session.getState().notice).toMatch(/^executed\. .*nothing more was approved/);
    expect(t.spoken.at(-1)).toBe("Tap to approve, or hold to dismiss.");
  });

  test("a proposal that can't be saved does not stop the next one", async () => {
    const t = setUpTwo();
    t.resolve.mockRejectedValueOnce(new Error("Try again in a moment."));
    await t.talk();
    await t.finishSpeech();
    await t.touch("tap");
    expect(t.spoken.at(-1)).toBe("Try again in a moment. 2 of 2. DETAILS");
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
  t.send.mockResolvedValue(answer({ actions: [] }));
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
  reply(answer());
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

test("it says it is listening only once the microphone is open", async () => {
  const t = setUp();
  let open: (recording: Awaited<ReturnType<typeof t.record>>) => void = () => {};
  t.record.mockReturnValue(new Promise((resolve) => (open = resolve)));
  await t.touch("tap");
  expect(t.phase()).toBe("starting");
  // Too early to mean "I'm done", so it must not end the turn.
  await t.touch("tap");
  expect(t.phase()).toBe("starting");
  open({ result: new Promise(() => {}), finish: vi.fn(), cancel: t.cancelRecording });
  await flush();
  expect(t.phase()).toBe("listening");
});

test("cancelling before the microphone opens releases it", async () => {
  const t = setUp();
  let open: (recording: Awaited<ReturnType<typeof t.record>>) => void = () => {};
  t.record.mockReturnValue(new Promise((resolve) => (open = resolve)));
  await t.touch("tap");
  await t.touch("hold");
  open({ result: new Promise(() => {}), finish: vi.fn(), cancel: t.cancelRecording });
  await flush();
  expect(t.cancelRecording).toHaveBeenCalledOnce();
  expect(t.phase()).toBe("idle");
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
