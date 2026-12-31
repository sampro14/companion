export type EndReason = "finished" | "silence";

const QUIET_AFTER_SPEECH_MS = 1_200;
const GIVE_UP_MS = 6_000;
const MAX_MS = 30_000;
const MIN_SPEECH_LEVEL = 0.01;
const ABOVE_BACKGROUND = 3;

/** Decides from loudness alone when someone has finished talking, or never started. */
export class Endpointer {
  #background = Infinity;
  #elapsed = 0;
  #lastSpeech: number | null = null;

  /** Feed one chunk's loudness (RMS, 0 to 1). Returns a reason once recording should end. */
  add(level: number, durationMs: number): EndReason | null {
    this.#elapsed += durationMs;
    // Falls to the quietest level at once and rises slowly, so speech doesn't become "background".
    this.#background = Math.min(level, this.#background * 1.005);
    if (level > Math.max(MIN_SPEECH_LEVEL, this.#background * ABOVE_BACKGROUND)) {
      this.#lastSpeech = this.#elapsed;
    }
    if (this.#lastSpeech === null) return this.#elapsed >= GIVE_UP_MS ? "silence" : null;
    const quietFor = this.#elapsed - this.#lastSpeech;
    return quietFor >= QUIET_AFTER_SPEECH_MS || this.#elapsed >= MAX_MS ? "finished" : null;
  }

  /** How long ago speech last ended. */
  get quietMs(): number {
    return this.#lastSpeech === null ? 0 : this.#elapsed - this.#lastSpeech;
  }
}
