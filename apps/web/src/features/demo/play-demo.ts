import type { Clip } from "@/features/voice/voice-provider";
import type { VoiceSession } from "@/features/voice/voice-session";

export const SCENES: Clip[] = [
  {
    src: "/demo/promise.wav",
    words: "Ravi ko Friday tak proposal bhejna hai, aur kal 3 baje uske saath call rakho",
  },
  { src: "/demo/calendar.wav", words: "Kal mere calendar mein kya kya hai?" },
  { src: "/demo/fact.wav", words: "Yaad rakhna, Ravi ka budget 5 lakh rupaye hai." },
  { src: "/demo/question.wav", words: "Ravi ka budget kitna tha?" },
];

/** Long enough for a viewer to see what is about to be approved. */
export const APPROVE_AFTER_MS = 1_500;
export const BETWEEN_SCENES_MS = 1_500;

type Options = {
  scenes: Clip[];
  session: Pick<VoiceSession, "getState" | "subscribe">;
  cue: (clip: Clip | null) => void;
  /** Touch the earbuds once, as a person would. */
  tap: () => void;
  signal: AbortSignal;
};

/**
 * Plays the recorded requests and touches the earbuds. Everything else is the real app: the
 * session still decides whether a touch counts, and still approves only what was read out.
 * Returns false if it had to stop early.
 */
export async function playDemo({ scenes, session, cue, tap, signal }: Options): Promise<boolean> {
  const phase = () => session.getState().phase;

  const until = (isTrue: () => boolean) =>
    new Promise<void>((resolve, reject) => {
      const check = () => {
        if (signal.aborted || isTrue()) stop();
      };
      const unsubscribe = session.subscribe(check);
      const stop = () => {
        unsubscribe();
        signal.removeEventListener("abort", check);
        if (signal.aborted) reject(signal.reason);
        else resolve();
      };
      signal.addEventListener("abort", check);
      check();
    });

  try {
    for (const scene of scenes) {
      cue(scene);
      tap();
      await until(() => phase() !== "idle");
      while (phase() !== "idle") {
        await until(() => phase() === "awaiting_approval" || phase() === "idle");
        if (phase() !== "awaiting_approval") break;
        const { action } = session.getState();
        await pause(APPROVE_AFTER_MS, signal);
        // Someone watching may have answered already, and a tap must not reach the next proposal.
        if (phase() === "awaiting_approval" && session.getState().action === action) tap();
        await until(() => phase() !== "awaiting_approval");
      }
      // A notice means the turn went wrong, so going on would make no sense.
      if (session.getState().notice) return false;
      await pause(BETWEEN_SCENES_MS, signal);
    }
    return true;
  } catch (error) {
    if (signal.aborted) return false;
    throw error;
  } finally {
    cue(null);
  }
}

function pause(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    const stop = () => {
      clearTimeout(timer);
      reject(signal.reason);
    };
    const timer = setTimeout(() => {
      signal.removeEventListener("abort", stop);
      resolve();
    }, ms);
    if (signal.aborted) stop();
    else signal.addEventListener("abort", stop, { once: true });
  });
}
