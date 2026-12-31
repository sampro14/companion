"use client";

import type { KeyboardEvent } from "react";

import { isInUse, type DeviceState } from "./device";
import { useDeviceState } from "./devices-provider";
import { DeviceIllustration } from "./illustrations";
import { LOW_BATTERY, type SimulatedDevice } from "./simulated-device";

function statusOf({ connection, worn }: DeviceState): string {
  if (connection === "off") return "Battery is empty";
  if (connection === "reconnecting") return "Reconnecting…";
  return worn ? "Connected" : "Connected, not worn";
}

export function DeviceCard({ device }: { device: SimulatedDevice }) {
  const state = useDeviceState(device);
  const { battery, connection, worn } = state;
  const batteryId = `${device.id}-battery`;

  const isPressKey = (event: KeyboardEvent) => event.key === " " || event.key === "Enter";

  return (
    <section aria-label={device.name} className="border-b border-line pb-6">
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="font-display text-lg font-semibold">{device.name}</h2>
        <p role="status" className="text-muted">
          {statusOf(state)}
        </p>
      </div>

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

      <div className="mt-2 flex items-center justify-between gap-3">
        <label className="flex min-h-11 items-center gap-2">
          <input
            type="checkbox"
            checked={worn}
            onChange={(event) => device.setWorn(event.target.checked)}
            className="size-5 accent-accent"
          />
          Wearing
        </label>
        <button
          type="button"
          className="min-h-11 underline disabled:no-underline disabled:opacity-60"
          disabled={connection !== "connected"}
          onClick={() => device.dropConnection()}
        >
          Drop connection
        </button>
      </div>
      <div className="flex min-h-11 items-center gap-3">
        <label htmlFor={batteryId}>Battery</label>
        <input
          id={batteryId}
          type="range"
          min={0}
          max={100}
          step={5}
          value={battery}
          aria-valuetext={`${battery}%`}
          onChange={(event) => device.setBattery(event.target.valueAsNumber)}
          className="min-w-0 flex-1 accent-accent"
        />
        <span
          className={`w-11 text-right tabular-nums ${battery <= LOW_BATTERY ? "font-semibold text-danger" : ""}`}
        >
          {battery}%
        </span>
      </div>
    </section>
  );
}
