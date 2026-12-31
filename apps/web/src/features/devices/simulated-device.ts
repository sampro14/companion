import {
  isInUse,
  type Device,
  type DeviceEvent,
  type DeviceKind,
  type DeviceState,
  type Gesture,
} from "./device";

export const HOLD_MS = 600;
export const DOUBLE_TAP_MS = 300;
export const RECONNECT_MS = 4_000;
export const LOW_BATTERY = 15;

type Timer = ReturnType<typeof setTimeout>;

/**
 * A wearable without the hardware. It turns presses into gestures the way firmware does and
 * can fail on demand: come off, lose its connection or run out of battery.
 */
export class SimulatedDevice implements Device {
  #state: DeviceState = { connection: "connected", worn: true, battery: 80 };
  #stateListeners = new Set<() => void>();
  #eventListeners = new Set<(event: DeviceEvent) => void>();
  #holdTimer?: Timer;
  #tapTimer?: Timer;
  #reconnectTimer?: Timer;

  constructor(
    readonly id: string,
    readonly kind: DeviceKind,
    readonly name: string,
  ) {}

  getState = (): DeviceState => this.#state;

  onStateChange = (listener: () => void) => {
    this.#stateListeners.add(listener);
    return () => void this.#stateListeners.delete(listener);
  };

  onEvent = (listener: (event: DeviceEvent) => void) => {
    this.#eventListeners.add(listener);
    return () => void this.#eventListeners.delete(listener);
  };

  /** A finger lands on the touch surface. */
  press() {
    if (!isInUse(this.#state) || this.#holdTimer) return;
    this.#holdTimer = setTimeout(() => {
      this.#cancelGesture();
      this.#gesture("hold");
    }, HOLD_MS);
  }

  /** The finger lifts. Does nothing if the press already became a hold or was cancelled. */
  release() {
    if (!this.#holdTimer) return;
    clearTimeout(this.#holdTimer);
    this.#holdTimer = undefined;
    if (this.#tapTimer) {
      this.#cancelGesture();
      this.#gesture("double_tap");
      return;
    }
    // Wait briefly: this may be the first half of a double tap.
    this.#tapTimer = setTimeout(() => {
      this.#tapTimer = undefined;
      this.#gesture("tap");
    }, DOUBLE_TAP_MS);
  }

  setWorn(worn: boolean) {
    this.#update({ worn });
  }

  setBattery(battery: number) {
    if (battery <= 0) {
      clearTimeout(this.#reconnectTimer);
      this.#update({ battery: 0, connection: "off" });
    } else {
      const wasOff = this.#state.connection === "off";
      this.#update({ battery, ...(wasOff && { connection: "connected" }) });
    }
  }

  /** Lose the Bluetooth link for a few seconds, as when walking away from the phone. */
  dropConnection() {
    if (this.#state.connection !== "connected") return;
    this.#update({ connection: "reconnecting" });
    this.#reconnectTimer = setTimeout(
      () => this.#update({ connection: "connected" }),
      RECONNECT_MS,
    );
  }

  #update(change: Partial<DeviceState>) {
    const before = this.#state;
    const after = { ...before, ...change };
    this.#state = after;
    // A gesture that was under way must not fire once the device is off or out of reach.
    if (!isInUse(after)) this.#cancelGesture();

    this.#stateListeners.forEach((listener) => listener());
    if (after.worn !== before.worn) this.#emit({ type: "worn", worn: after.worn });
    if (after.connection !== before.connection) {
      this.#emit({ type: "connection", connection: after.connection });
    }
    if (after.battery > 0 && after.battery <= LOW_BATTERY && before.battery > LOW_BATTERY) {
      this.#emit({ type: "battery_low", battery: after.battery });
    }
  }

  #cancelGesture() {
    clearTimeout(this.#holdTimer);
    clearTimeout(this.#tapTimer);
    this.#holdTimer = undefined;
    this.#tapTimer = undefined;
  }

  #gesture(gesture: Gesture) {
    this.#emit({ type: "gesture", gesture });
  }

  #emit(event: DeviceEvent) {
    this.#eventListeners.forEach((listener) => listener(event));
  }
}
