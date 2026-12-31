import type { Gesture } from "@/features/devices/device";
import type { Action, Message } from "@/lib/api/client";

import type { RecordingInProgress } from "./recorder";
import type { Speech } from "./speaker";

export const APPROVAL_WINDOW_MS = 30_000;

export type VoicePhase =
  | "idle"
  | "listening"
  | "thinking"
  | "speaking"
  /** Reading a proposal aloud. It can't be approved yet, because it hasn't all been heard. */
  | "reading"
  | "awaiting_approval"
  | "saving";

export type VoiceState = Readonly<{
  phase: VoicePhase;
  /** Explains why the last turn stopped early. */
  notice: string | null;
  /** From the end of speech to the start of the reply. */
  replyDelayMs: number | null;
}>;

/** Everything the session needs from outside, so that it can be tested without a browser. */
export type VoicePorts = {
  record(): Promise<RecordingInProgress>;
  send(audio: Blob): Promise<Message>;
  resolve(action: Action, verb: "approve" | "reject"): Promise<Action>;
  speak(text: string): Speech;
  /** Spoken form of a proposal, built from what is stored and not from the model's words. */
  readOut(action: Action): string;
  readResult(action: Action): string;
};

/**
 * One hands-free conversation, driven by touches on a wearable.
 *
 * Two rules keep approval safe. A tap approves only after the whole proposal has been read
 * out, and losing the device at any point approves nothing.
 */
export class VoiceSession {
  #state: VoiceState = { phase: "idle", notice: null, replyDelayMs: null };
  #listeners = new Set<() => void>();
  #deviceId: string | null = null;
  #recording: RecordingInProgress | null = null;
  #speech: Speech | null = null;
  #action: Action | null = null;
  #approvalTimer?: ReturnType<typeof setTimeout>;
  /** Goes up whenever a turn ends, so late results from an old turn are ignored. */
  #turn = 0;

  constructor(private readonly ports: VoicePorts) {}

  getState = (): VoiceState => this.#state;

  subscribe = (listener: () => void) => {
    this.#listeners.add(listener);
    return () => void this.#listeners.delete(listener);
  };

  onGesture(deviceId: string, gesture: Gesture) {
    const { phase } = this.#state;
    if (phase === "idle") {
      if (gesture === "tap") void this.#listen(deviceId);
      return;
    }
    // Another device must not answer a question that this one asked.
    if (deviceId !== this.#deviceId) return;

    if (gesture === "hold") {
      if (phase === "reading" || phase === "awaiting_approval") void this.#settle("reject");
      else if (phase !== "saving") this.#end();
    } else if (gesture === "double_tap") {
      if ((phase === "reading" || phase === "awaiting_approval") && this.#action) {
        void this.#readProposal(this.#action);
      }
    } else if (phase === "listening") {
      this.#recording?.finish();
    } else if (phase === "speaking") {
      void this.#listen(deviceId);
    } else if (phase === "awaiting_approval") {
      void this.#settle("approve");
    }
  }

  /** The device came off, lost its connection or ran out of battery. */
  onDeviceLost(deviceId: string) {
    if (deviceId !== this.#deviceId || this.#state.phase === "saving") return;
    this.#end(
      this.#action
        ? "Your device disconnected, so nothing was approved. The proposal is still in the chat."
        : "Your device disconnected.",
    );
  }

  dispose() {
    this.#end();
  }

  async #listen(deviceId: string) {
    this.#end();
    const turn = this.#turn;
    this.#deviceId = deviceId;
    this.#set({ phase: "listening", notice: null, replyDelayMs: null });

    let recording: RecordingInProgress;
    try {
      recording = await this.ports.record();
    } catch (error) {
      if (turn === this.#turn) this.#end(microphoneProblem(error));
      return;
    }
    if (turn !== this.#turn) return recording.cancel();
    this.#recording = recording;

    const { audio, speechEndedAt } = await recording.result;
    if (turn !== this.#turn) return;
    this.#recording = null;
    if (!audio) return this.#end("I didn't hear anything.");
    this.#set({ phase: "thinking" });

    let message: Message;
    try {
      message = await this.ports.send(audio);
    } catch (error) {
      if (turn === this.#turn) await this.#say(errorText(error));
      return;
    }
    if (turn !== this.#turn) return;
    this.#set({ replyDelayMs: Math.round(performance.now() - speechEndedAt) });
    if (message.action?.status === "pending") await this.#readProposal(message.action);
    else await this.#say(message.reply);
  }

  async #readProposal(action: Action) {
    const turn = ++this.#turn;
    clearTimeout(this.#approvalTimer);
    this.#speech?.stop();
    this.#action = action;
    this.#set({ phase: "reading" });

    this.#speech = this.ports.speak(this.ports.readOut(action));
    const heardAll = await this.#speech.finished;
    if (turn !== this.#turn) return;
    if (!heardAll) {
      return this.#end("I couldn't read the proposal aloud. You can approve it in the chat.");
    }
    this.#set({ phase: "awaiting_approval" });
    this.#speech = this.ports.speak("Tap to approve, or hold to dismiss.");
    this.#approvalTimer = setTimeout(
      () => this.#end("Nothing was approved. The proposal is still in the chat."),
      APPROVAL_WINDOW_MS,
    );
  }

  async #settle(verb: "approve" | "reject") {
    const action = this.#action;
    if (!action) return;
    const turn = ++this.#turn;
    clearTimeout(this.#approvalTimer);
    this.#speech?.stop();
    this.#set({ phase: "saving" });
    let result: string;
    try {
      result = this.ports.readResult(await this.ports.resolve(action, verb));
    } catch (error) {
      result = errorText(error);
    }
    if (turn === this.#turn) await this.#say(result);
  }

  async #say(text: string) {
    const turn = ++this.#turn;
    this.#action = null;
    this.#set({ phase: "speaking" });
    this.#speech = this.ports.speak(text);
    const heardAll = await this.#speech.finished;
    // The words are worth showing if they could not be heard.
    if (turn === this.#turn) this.#end(heardAll ? null : text);
  }

  #end(notice: string | null = null) {
    this.#turn++;
    clearTimeout(this.#approvalTimer);
    this.#recording?.cancel();
    this.#speech?.stop();
    this.#recording = null;
    this.#speech = null;
    this.#action = null;
    this.#deviceId = null;
    this.#set({ phase: "idle", notice });
  }

  #set(change: Partial<VoiceState>) {
    this.#state = { ...this.#state, ...change };
    this.#listeners.forEach((listener) => listener());
  }
}

function errorText(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong. Try again.";
}

function microphoneProblem(error: unknown): string {
  const name = error instanceof DOMException ? error.name : "";
  if (name === "NotAllowedError") {
    return "The microphone is blocked. Allow it in your browser's site settings.";
  }
  if (name === "NotFoundError") return "No microphone was found.";
  return "The microphone couldn't be started.";
}
