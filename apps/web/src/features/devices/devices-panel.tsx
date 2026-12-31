"use client";

import { VoiceStatus } from "@/features/voice/voice-status";

import type { DeviceEvent } from "./device";
import { DeviceCard } from "./device-card";
import { useDevices } from "./devices-provider";

const GESTURES = { tap: "Tap", double_tap: "Double tap", hold: "Press and hold" } as const;
const CONNECTIONS = {
  connected: "Connected",
  reconnecting: "Connection lost",
  off: "Switched off",
} as const;

function describeEvent(event: DeviceEvent): string {
  switch (event.type) {
    case "gesture":
      return GESTURES[event.gesture];
    case "connection":
      return CONNECTIONS[event.connection];
    case "worn":
      return event.worn ? "Put on" : "Taken off";
    case "battery_low":
      return `Low battery (${event.battery}%)`;
  }
}

export function DevicesPanel() {
  const { devices, log } = useDevices();
  return (
    <div className="flex flex-col gap-6">
      <p id="gesture-help" className="text-muted">
        These devices are simulated. They use this computer&apos;s microphone and speaker.
      </p>
      <VoiceStatus />
      {devices.map((device) => (
        <DeviceCard key={device.id} device={device} />
      ))}
      <section aria-label="Device activity">
        <h2 className="font-display text-lg font-semibold">What the app received</h2>
        {log.length === 0 ? (
          <p className="mt-1 text-muted">Nothing yet.</p>
        ) : (
          <ol aria-live="polite" className="mt-1">
            {log.map(({ id, deviceName, at, event }) => (
              <li key={id} className="flex justify-between gap-3 py-1">
                <span>
                  {deviceName}: {describeEvent(event)}
                </span>
                <time dateTime={at.toISOString()} className="text-muted tabular-nums">
                  {at.toLocaleTimeString("en-GB")}
                </time>
              </li>
            ))}
          </ol>
        )}
      </section>
    </div>
  );
}
