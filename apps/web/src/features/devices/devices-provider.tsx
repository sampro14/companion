"use client";

import {
  createContext,
  useContext,
  useEffect,
  useState,
  useSyncExternalStore,
  type ReactNode,
} from "react";

import type { Device, DeviceEvent, DeviceState } from "./device";
import { SimulatedDevice } from "./simulated-device";

export type LogEntry = { id: number; deviceName: string; at: Date; event: DeviceEvent };

const LOG_SIZE = 8;

const DevicesContext = createContext<{ devices: SimulatedDevice[]; log: LogEntry[] } | null>(null);

function createDevices() {
  return [
    new SimulatedDevice("earbuds", "earbuds", "Earbuds"),
    new SimulatedDevice("glasses", "glasses", "Glasses"),
  ];
}

/** Owns the devices, so they keep their state while their panel is closed. */
export function DevicesProvider({ children }: { children: ReactNode }) {
  const [devices] = useState(createDevices);
  const [log, setLog] = useState<LogEntry[]>([]);

  useEffect(() => {
    const unsubscribes = devices.map((device) =>
      device.onEvent((event) =>
        setLog((entries) => [
          { id: (entries[0]?.id ?? 0) + 1, deviceName: device.name, at: new Date(), event },
          ...entries.slice(0, LOG_SIZE - 1),
        ]),
      ),
    );
    return () => unsubscribes.forEach((unsubscribe) => unsubscribe());
  }, [devices]);

  return <DevicesContext value={{ devices, log }}>{children}</DevicesContext>;
}

export function useDevices() {
  const context = useContext(DevicesContext);
  if (!context) throw new Error("useDevices needs a DevicesProvider above it");
  return context;
}

export function useDeviceState(device: Device): DeviceState {
  return useSyncExternalStore(device.onStateChange, device.getState, device.getState);
}
