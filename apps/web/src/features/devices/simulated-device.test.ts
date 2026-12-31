import { beforeEach, describe, expect, test, vi } from "vitest";

import type { DeviceEvent } from "./device";
import { DOUBLE_TAP_MS, HOLD_MS, RECONNECT_MS, SimulatedDevice } from "./simulated-device";

let device: SimulatedDevice;
let events: DeviceEvent[];

beforeEach(() => {
  vi.useFakeTimers();
  device = new SimulatedDevice("buds", "earbuds", "Earbuds");
  events = [];
  device.onEvent((event) => events.push(event));
  return () => vi.useRealTimers();
});

const tap = () => {
  device.press();
  device.release();
};
const gestures = () => events.flatMap((e) => (e.type === "gesture" ? [e.gesture] : []));

describe("gestures", () => {
  test("one press is a tap, once a second one can no longer follow", () => {
    tap();
    expect(gestures()).toEqual([]);
    vi.advanceTimersByTime(DOUBLE_TAP_MS);
    expect(gestures()).toEqual(["tap"]);
  });

  test("two quick presses are one double tap, not also a tap", () => {
    tap();
    vi.advanceTimersByTime(DOUBLE_TAP_MS - 1);
    tap();
    vi.advanceTimersByTime(5_000);
    expect(gestures()).toEqual(["double_tap"]);
  });

  test("two slow presses are two taps", () => {
    tap();
    vi.advanceTimersByTime(DOUBLE_TAP_MS);
    tap();
    vi.advanceTimersByTime(DOUBLE_TAP_MS);
    expect(gestures()).toEqual(["tap", "tap"]);
  });

  test("a long press is a hold, and lifting the finger adds nothing", () => {
    device.press();
    vi.advanceTimersByTime(HOLD_MS);
    device.release();
    vi.advanceTimersByTime(5_000);
    expect(gestures()).toEqual(["hold"]);
  });
});

describe("failures", () => {
  test.each([
    ["not worn", () => device.setWorn(false)],
    ["out of battery", () => device.setBattery(0)],
    ["disconnected", () => device.dropConnection()],
  ])("ignores presses while %s", (_, fail) => {
    fail();
    tap();
    vi.advanceTimersByTime(DOUBLE_TAP_MS);
    expect(gestures()).toEqual([]);
  });

  test("taking the device off cancels a gesture that was under way", () => {
    tap();
    device.setWorn(false);
    vi.advanceTimersByTime(5_000);
    expect(gestures()).toEqual([]);
  });

  test("a dropped connection comes back by itself", () => {
    device.dropConnection();
    vi.advanceTimersByTime(RECONNECT_MS);
    expect(events).toEqual([
      { type: "connection", connection: "reconnecting" },
      { type: "connection", connection: "connected" },
    ]);
  });

  test("a flat battery stays off until charged, even if it was reconnecting", () => {
    device.dropConnection();
    device.setBattery(0);
    vi.advanceTimersByTime(RECONNECT_MS);
    expect(device.getState().connection).toBe("off");
    device.setBattery(50);
    expect(device.getState().connection).toBe("connected");
  });

  test("warns once on the way down to a low battery", () => {
    device.setBattery(15);
    device.setBattery(10);
    expect(events).toEqual([{ type: "battery_low", battery: 15 }]);
  });
});

test("state keeps its identity until it changes, and unsubscribing works", () => {
  const listener = vi.fn();
  const unsubscribe = device.onStateChange(listener);
  expect(device.getState()).toBe(device.getState());
  device.setWorn(false);
  unsubscribe();
  device.setWorn(true);
  expect(listener).toHaveBeenCalledTimes(1);
});
