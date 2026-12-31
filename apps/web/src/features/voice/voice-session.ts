import type { Gesture } from "@/features/devices/device";
import type { Action, Message } from "@/lib/api/client";

import type { RecordingInProgress } from "./recorder";
import type { Speech } from "./speaker";

export const APPROVAL_WINDOW_MS = 30_000;

export type VoicePhase =
  | "idle"
  /** Opening the microphone. Nothing said now would be recorded. */
  | "starting"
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
  /** Which proposal is being settled, when there are several. */
  progress: { current: number; total: number } | null;
  /** What is being said aloud, or was said last. */
  caption: string | null;
  /** The request being answered, or answered last. */
  message: Message | null;
  /** The proposal a touch would settle now. */
  action: Action | null;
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
 * Three rules keep approval safe. A tap approves only after the whole proposal has been read
 * out, one tap settles one proposal, and losing the device at any point approves nothing more.
 */
export class VoiceSession {
  #state: VoiceState = {
    phase: "idle",
    notice: null,
    replyDelayMs: null,
    progress: null,
    caption: null,
    message: null,
    action: null,
  };
  #listeners = new Set<() => void>();
  #deviceId: string | null = null;
  #recording: RecordingInProgress | null = null;
  #speech: Speech | null = null;
  /** The proposals from one message, settled one after another. */
  #proposals: Action[] = [];
  #index = 0;
  /** Said once every proposal is settled, such as a question about the rest of the request. */
  #followUp = "";
  #lostWhileSaving = false;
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
      if ((phase === "reading" || phase === "awaiting_approval") && this.#current) {
        void this.#readProposal();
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
    if (deviceId !== this.#deviceId) return;
    if (this.#state.phase === "saving") {
      // That answer was already given. Finish saving it, but don't go on to the next one.
      this.#lostWhileSaving = true;
      return;
    }
    this.#end(
      this.#current
        ? `Your device disconnected, so ${this.#unsettled()}`
        : "Your device disconnected.",
    );
  }

  get #current(): Action | undefined {
    return this.#proposals[this.#index];
  }

  #unsettled(): string {
    const nothing = this.#index > 0 ? "nothing more was approved" : "nothing was approved";
    const left = this.#proposals.length - this.#index;
    return `${nothing}. ${left > 1 ? "The other proposals are" : "The proposal is"} still in the chat.`;
  }

  dispose() {
    this.#end();
  }

  async #listen(deviceId: string) {
    this.#end();
    const turn = this.#turn;
    this.#deviceId = deviceId;
    this.#set({
      phase: "starting",
      notice: null,
      replyDelayMs: null,
      caption: null,
      message: null,
    });

    let recording: RecordingInProgress;
    try {
      recording = await this.ports.record();
    } catch (error) {
      if (turn === this.#turn) this.#end(microphoneProblem(error));
      return;
    }
    if (turn !== this.#turn) return recording.cancel();
    this.#recording = recording;
    this.#set({ phase: "listening" });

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
    this.#set({ message, replyDelayMs: Math.round(performance.now() - speechEndedAt) });
    const proposals = message.actions.filter((action) => action.status === "pending");
    if (proposals.length === 0) return this.#say(message.reply);
    this.#proposals = proposals;
    this.#index = 0;
    this.#followUp = message.follow_up;
    // Say what the listener must know before deciding, such as a time that was taken.
    const important = message.steps.filter((step) => step.important).map((step) => step.text);
    await this.#readProposal(important.join(" "));
  }

  async #readProposal(before = "") {
    const action = this.#current;
    if (!action) return;
    const turn = ++this.#turn;
    clearTimeout(this.#approvalTimer);
    this.#speech?.stop();
    const total = this.#proposals.length;
    const progress = total > 1 ? { current: this.#index + 1, total } : null;
    this.#set({ phase: "reading", progress, action });

    const count = progress ? `${progress.current} of ${total}.` : "";
    const text = [before, count, this.ports.readOut(action)].filter(Boolean).join(" ");
    this.#speak(text);
    const heardAll = await this.#speech?.finished;
    if (turn !== this.#turn) return;
    if (!heardAll) {
      return this.#end("I couldn't read the proposal aloud. You can approve it in the chat.");
    }
    this.#set({ phase: "awaiting_approval" });
    this.#speak("Tap to approve, or hold to dismiss.");
    this.#approvalTimer = setTimeout(
      () => this.#end(capitalize(this.#unsettled())),
      APPROVAL_WINDOW_MS,
    );
  }

  async #settle(verb: "approve" | "reject") {
    const action = this.#current;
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
    if (turn !== this.#turn) return;
    this.#index++;
    if (this.#lostWhileSaving) {
      const rest = this.#current ? ` Your device disconnected, so ${this.#unsettled()}` : "";
      return this.#end(asSentence(result) + rest);
    }
    if (this.#current) return this.#readProposal(asSentence(result));
    await this.#say(this.#followUp ? `${asSentence(result)} ${this.#followUp}` : result);
  }

  async #say(text: string) {
    const turn = ++this.#turn;
    this.#proposals = [];
    this.#set({ phase: "speaking", progress: null, action: null });
    this.#speak(text);
    const heardAll = await this.#speech?.finished;
    // The words are worth showing if they could not be heard.
    if (turn === this.#turn) this.#end(heardAll ? null : text);
  }

  #speak(text: string) {
    this.#set({ caption: text });
    this.#speech = this.ports.speak(text);
  }

  #end(notice: string | null = null) {
    this.#turn++;
    clearTimeout(this.#approvalTimer);
    this.#recording?.cancel();
    this.#speech?.stop();
    this.#recording = null;
    this.#speech = null;
    this.#proposals = [];
    this.#lostWhileSaving = false;
    this.#deviceId = null;
    this.#set({ phase: "idle", notice, progress: null, action: null });
  }

  #set(change: Partial<VoiceState>) {
    this.#state = { ...this.#state, ...change };
    this.#listeners.forEach((listener) => listener());
  }
}

const capitalize = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

const asSentence = (text: string) => (/[.!?]$/.test(text) ? text : `${text}.`);

function errorText(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong. Try again.";
}

function microphoneProblem(error: unknown): string {
  if (error instanceof Error && !(error instanceof DOMException)) return error.message;
  const name = error instanceof DOMException ? error.name : "";
  if (name === "NotAllowedError") {
    return "The microphone is blocked. Allow it in your browser's site settings.";
  }
  if (name === "NotFoundError") return "No microphone was found.";
  return "The microphone couldn't be started.";
}
