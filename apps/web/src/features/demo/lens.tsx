import { describe } from "@/features/actions/describe";
import type { VoiceState } from "@/features/voice/voice-session";

const LABELS: Record<Exclude<VoiceState["phase"], "idle">, string> = {
  starting: "Starting…",
  listening: "Listening…",
  thinking: "Thinking…",
  speaking: "Answer",
  reading: "Reading it out…",
  awaiting_approval: "Approve this?",
  saving: "Saving…",
};

type Props = Pick<VoiceState, "phase" | "action" | "progress" | "caption"> & {
  isOn: boolean;
  timeZone: string;
};

/** What the wearer would see in the glasses: only what matters this second. */
export function Lens({ phase, action, progress, caption, isOn, timeZone }: Props) {
  const card = action && describe(action.payload, timeZone);
  return (
    <section
      aria-label="View through the glasses"
      className="flex min-h-52 flex-col rounded-[2.5rem_2.5rem_5rem_5rem] border-4 border-line-strong bg-[#0c1412] px-8 pt-5 pb-8 text-[#d9f5ec]"
    >
      <div className="flex justify-between gap-3 text-[#8fc4b5]">
        <span>{isOn && phase !== "idle" ? LABELS[phase] : "Glasses view"}</span>
        {isOn && progress && (
          <span>
            {progress.current} of {progress.total}
          </span>
        )}
      </div>
      <div className="flex flex-1 flex-col items-center justify-center py-2 text-center">
        {!isOn ? (
          <p className="text-[#8fc4b5]">Not connected or not worn</p>
        ) : card ? (
          <>
            <p className="text-[#8fc4b5]">{card.label}</p>
            <p className="font-display text-2xl font-semibold wrap-anywhere">{card.title}</p>
            <p className="wrap-anywhere">
              {card.details.map(({ term, value }) => `${term}: ${value}`).join("  ·  ")}
            </p>
          </>
        ) : phase === "speaking" ? (
          <p className="max-w-prose text-lg wrap-anywhere">{caption}</p>
        ) : phase === "idle" ? (
          <p className="text-[#8fc4b5]">Tap a device to talk</p>
        ) : null}
      </div>
      {isOn && phase === "awaiting_approval" && (
        <p className="mx-auto rounded-full bg-waiting px-4 font-semibold text-on-waiting">
          Tap to approve, hold to dismiss
        </p>
      )}
    </section>
  );
}
