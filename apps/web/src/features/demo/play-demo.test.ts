import { beforeEach, expect, test, vi } from "vitest";

import type { VoiceState } from "@/features/voice/voice-session";
import type { Action } from "@/lib/api/client";

import { APPROVE_AFTER_MS, BETWEEN_SCENES_MS, playDemo } from "./play-demo";

const first = { id: "a1" } as Action;
const second = { id: "a2" } as Action;
const scene = { src: "/a.wav", words: "a" };

function setUp(scenes = [scene]) {
  let state = { phase: "idle", action: null, notice: null } as unknown as VoiceState;
  const listeners = new Set<() => void>();
  const controller = new AbortController();
  const tap = vi.fn();
  const cue = vi.fn();
  const finished = playDemo({
    scenes,
    session: {
      getState: () => state,
      subscribe: (listener) => {
        listeners.add(listener);
        return () => void listeners.delete(listener);
      },
    },
    cue,
    tap,
    signal: controller.signal,
  });
  return {
    tap,
    cue,
    finished,
    controller,
    listeners,
    async set(change: Partial<VoiceState>) {
      state = { ...state, ...change };
      [...listeners].forEach((listener) => listener());
      await vi.advanceTimersByTimeAsync(0);
    },
  };
}

beforeEach(() => {
  vi.useFakeTimers();
  return () => vi.useRealTimers();
});

test("taps once to talk and once for each proposal, then moves on", async () => {
  const demo = setUp([scene, scene]);
  expect(demo.cue).toHaveBeenLastCalledWith(scene);
  expect(demo.tap).toHaveBeenCalledTimes(1);

  await demo.set({ phase: "reading", action: first });
  await vi.advanceTimersByTimeAsync(10_000);
  expect(demo.tap).toHaveBeenCalledTimes(1); // still being read out
  await demo.set({ phase: "awaiting_approval" });
  await vi.advanceTimersByTimeAsync(APPROVE_AFTER_MS);
  expect(demo.tap).toHaveBeenCalledTimes(2);

  await demo.set({ phase: "reading", action: second });
  await demo.set({ phase: "awaiting_approval" });
  await vi.advanceTimersByTimeAsync(APPROVE_AFTER_MS);
  expect(demo.tap).toHaveBeenCalledTimes(3);

  await demo.set({ phase: "idle", action: null });
  await vi.advanceTimersByTimeAsync(BETWEEN_SCENES_MS);
  expect(demo.tap).toHaveBeenCalledTimes(4); // the second scene
  await demo.set({ phase: "speaking" });
  await demo.set({ phase: "idle" });
  await vi.advanceTimersByTimeAsync(BETWEEN_SCENES_MS);
  await expect(demo.finished).resolves.toBe(true);
  expect(demo.cue).toHaveBeenLastCalledWith(null);
});

test("does not approve the next proposal if someone answered this one first", async () => {
  const demo = setUp();
  await demo.set({ phase: "awaiting_approval", action: first });
  await vi.advanceTimersByTimeAsync(APPROVE_AFTER_MS - 100);
  await demo.set({ phase: "reading", action: second });
  await vi.advanceTimersByTimeAsync(200);
  expect(demo.tap).toHaveBeenCalledTimes(1);
});

test("stops when a turn goes wrong", async () => {
  const demo = setUp([scene, scene]);
  await demo.set({ phase: "listening" });
  await demo.set({ phase: "idle", notice: "Your device disconnected." });
  await expect(demo.finished).resolves.toBe(false);
  expect(demo.tap).toHaveBeenCalledTimes(1);
});

test("stopping the demo approves nothing and leaves nothing running", async () => {
  const demo = setUp();
  await demo.set({ phase: "awaiting_approval", action: first });
  demo.controller.abort();
  await vi.advanceTimersByTimeAsync(APPROVE_AFTER_MS);
  await expect(demo.finished).resolves.toBe(false);
  expect(demo.tap).toHaveBeenCalledTimes(1);
  expect(demo.listeners.size).toBe(0);
});
