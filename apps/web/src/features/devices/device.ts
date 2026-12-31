/**
 * The contract every wearable meets, simulated or real. The rest of the app depends only on
 * this file, so supporting real hardware means adding another implementation.
 */

export type DeviceKind = "earbuds" | "glasses";
export type Gesture = "tap" | "double_tap" | "hold";
export type Connection = "connected" | "reconnecting" | "off";

export type DeviceState = Readonly<{
  connection: Connection;
  worn: boolean;
  /** 0 to 100. */
  battery: number;
}>;

export type DeviceEvent =
  | { type: "gesture"; gesture: Gesture }
  | { type: "connection"; connection: Connection }
  | { type: "worn"; worn: boolean }
  | { type: "battery_low"; battery: number };

type Unsubscribe = () => void;

export interface Device {
  readonly id: string;
  readonly kind: DeviceKind;
  readonly name: string;
  /** Returns the same object until something changes. */
  getState(): DeviceState;
  onStateChange(listener: () => void): Unsubscribe;
  onEvent(listener: (event: DeviceEvent) => void): Unsubscribe;
}

/** Gestures count only while the device is on the body and connected. */
export function isInUse(state: DeviceState): boolean {
  return state.worn && state.connection === "connected";
}
