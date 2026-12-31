import type { VoicePhase } from "@/features/voice/voice-session";

/** Someone wearing both devices. Rings show whether sound is going in or out. */
export function Wearer({
  phase,
  earbudsOn,
  glassesOn,
}: {
  phase: VoicePhase;
  earbudsOn: boolean;
  glassesOn: boolean;
}) {
  const isTalking = phase === "listening";
  const isHearing = phase === "speaking" || phase === "reading" || phase === "awaiting_approval";
  return (
    <svg
      viewBox="0 0 320 250"
      aria-hidden="true"
      className="mx-auto h-full max-h-64 min-h-40 w-full text-ink"
      fill="none"
      stroke="currentColor"
      strokeWidth="3"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {/* Shoulders, neck and head */}
      <path
        d="M48 250 q6 -44 62 -52 q22 -4 24 -18 v-14 h52 v14 q2 14 24 18 q56 8 62 52"
        fill="var(--bubble)"
      />
      <path
        d="M106 96 q0 -58 54 -58 t54 58 q0 34 -16 56 q-16 22 -38 22 t-38 -22 q-16 -22 -16 -56 z"
        fill="var(--surface)"
      />
      <path
        d="M104 98 q-8 -74 56 -76 q64 2 56 76 q-8 -30 -28 -40 q-34 12 -64 2 q-14 12 -20 38 z"
        fill="currentColor"
      />
      <path d="M160 104 v18 q-1 5 -7 5" />
      <path d={isTalking ? "M146 144 q14 14 28 0 q-14 -5 -28 0 z" : "M146 145 q14 8 28 0"} />

      {/* Ears */}
      <path d="M106 94 q-13 -4 -13 11 t15 15 M214 94 q13 -4 13 11 t-15 15" fill="var(--surface)" />

      <g className={glassesOn ? "text-accent" : "text-line-strong opacity-30"} strokeWidth="4">
        <path
          d="M114 88 h38 v10 q0 16 -19 16 t-19 -16 z M168 88 h38 v10 q0 16 -19 16 t-19 -16 z"
          fill="var(--accent)"
          fillOpacity={phase === "idle" ? 0.08 : 0.28}
        />
        <path d="M152 92 q8 -5 16 0 M114 90 l-10 -2 M206 90 l10 -2" />
      </g>
      <g className={earbudsOn ? "text-accent" : "text-line-strong opacity-30"} strokeWidth="4">
        <path d="M100 108 v18 M220 108 v18" strokeWidth="7" />
        <circle cx="100" cy="106" r="6" fill="currentColor" />
        <circle cx="220" cy="106" r="6" fill="currentColor" />
      </g>

      {isHearing && earbudsOn && (
        <g className="text-accent motion-safe:animate-pulse">
          <path d="M80 90 q-10 16 0 32 M66 82 q-16 24 0 48" />
          <path d="M240 90 q10 16 0 32 M254 82 q16 24 0 48" />
        </g>
      )}
    </svg>
  );
}
