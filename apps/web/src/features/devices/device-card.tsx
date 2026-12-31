"use client";

import type { DeviceState } from "./device";
import { useDeviceState } from "./devices-provider";
import { LOW_BATTERY, type SimulatedDevice } from "./simulated-device";
import { TouchSurface } from "./touch-surface";

function statusOf({ connection, worn }: DeviceState): string {
  if (connection === "off") return "Battery is empty";
  if (connection === "reconnecting") return "Reconnecting…";
  return worn ? "Connected" : "Connected, not worn";
}

export function DeviceCard({ device }: { device: SimulatedDevice }) {
  const state = useDeviceState(device);
  const { battery, connection, worn } = state;
  const batteryId = `${device.id}-battery`;

  return (
    <section aria-label={device.name} className="border-b border-line pb-6">
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="font-display text-lg font-semibold">{device.name}</h2>
        <p role="status" className="text-muted">
          {statusOf(state)}
        </p>
      </div>

      <TouchSurface device={device} />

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
