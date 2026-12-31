"use client";

import type { KeyboardEvent } from "react";

import { isInUse } from "./device";
import { useDeviceState } from "./devices-provider";
import { DeviceIllustration } from "./illustrations";
import type { SimulatedDevice } from "./simulated-device";

const isPressKey = (event: KeyboardEvent) => event.key === " " || event.key === "Enter";

/** The part of a wearable you touch. Presses become gestures inside the device. */
export function TouchSurface({ device }: { device: SimulatedDevice }) {
  const state = useDeviceState(device);
  return (
    <button
      type="button"
      aria-label={`Touch the ${device.name.toLowerCase()}`}
      aria-describedby="gesture-help"
      aria-disabled={!isInUse(state)}
      onPointerDown={() => device.press()}
      onPointerUp={() => device.release()}
      onPointerLeave={() => device.release()}
      onPointerCancel={() => device.release()}
      onKeyDown={(event) => isPressKey(event) && !event.repeat && device.press()}
      onKeyUp={(event) => isPressKey(event) && device.release()}
      onBlur={() => device.release()}
      onContextMenu={(event) => event.preventDefault()}
      className="mt-2 w-full touch-manipulation rounded-xl border border-line-strong bg-bubble py-3 text-ink select-none active:text-accent aria-disabled:border-dashed aria-disabled:bg-transparent aria-disabled:text-muted"
    >
      <DeviceIllustration kind={device.kind} />
    </button>
  );
}
