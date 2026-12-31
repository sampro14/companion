"use client";

import type { VoicePhase } from "./voice-session";
import { useVoice } from "./voice-provider";

const PHASES: Record<Exclude<VoicePhase, "idle">, { title: string; hint: string }> = {
  starting: { title: "Starting the microphone…", hint: "Hold to cancel." },
  listening: { title: "Listening…", hint: "Tap when you're done, or hold to cancel." },
  thinking: { title: "Thinking…", hint: "Hold to cancel." },
  speaking: { title: "Speaking…", hint: "Tap to talk again, or hold to stop." },
  reading: { title: "Reading the proposal…", hint: "Hold to dismiss, or double tap to restart." },
  awaiting_approval: {
    title: "Approve this?",
    hint: "Tap to approve, hold to dismiss, or double tap to hear it again.",
  },
  saving: { title: "Saving…", hint: "" },
};

/** What the voice assistant is doing and what a touch would do now. */
export function VoiceStatus({ hideWhenIdle = false }: { hideWhenIdle?: boolean }) {
  const { phase, notice, replyDelayMs, progress, isAvailable } = useVoice();
  if (isAvailable === undefined) return null;
  if (hideWhenIdle && phase === "idle" && !notice) return null;

  if (phase === "idle") {
    return (
      <div role="status">
        <p>
          {notice ??
            (isAvailable
              ? "Tap a device, then speak in English or Hinglish."
              : "Talking is off because this server has no speech model. You can still type.")}
        </p>
        {replyDelayMs !== null && (
          <p className="text-muted">
            The last reply started {(replyDelayMs / 1000).toFixed(1)} s after you stopped talking.
          </p>
        )}
      </div>
    );
  }
  const { title, hint } = PHASES[phase];
  return (
    <div role="status">
      <p
        className={`w-fit font-semibold ${phase === "awaiting_approval" ? "rounded-full bg-waiting px-3 text-on-waiting" : "text-accent"}`}
      >
        {title}
        {progress && ` ${progress.current} of ${progress.total}`}
      </p>
      <p className="text-muted">{hint}</p>
    </div>
  );
}
