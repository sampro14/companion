import type { DeviceKind } from "./device";

/** Line drawings that take their colour from the text around them. */
export function DeviceIllustration({ kind }: { kind: DeviceKind }) {
  return (
    <svg
      viewBox="0 0 200 84"
      aria-hidden="true"
      className="h-24 w-full"
      fill="var(--surface)"
      stroke="currentColor"
      strokeWidth="3"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {kind === "earbuds" ? (
        <>
          <Earbud />
          <g transform="translate(200 0) scale(-1 1)">
            <Earbud />
          </g>
        </>
      ) : (
        <>
          <path d="M22 26 L10 20 M178 26 L190 20" />
          <path d="M22 26 h64 q4 0 4 5 v14 q0 23 -31 23 q-37 0 -37 -27 z" />
          <path d="M178 26 h-64 q-4 0 -4 5 v14 q0 23 31 23 q37 0 37 -27 z" />
          <path d="M90 36 q10 -7 20 0" fill="none" />
          <circle cx="31" cy="34" r="3.5" fill="currentColor" stroke="none" />
          <circle cx="169" cy="34" r="3.5" fill="none" strokeWidth="2" />
        </>
      )}
    </svg>
  );
}

function Earbud() {
  return (
    <>
      <path d="M58 38 l12 34 q2 6 8 4 q6 -2 4 -8 l-10 -32 z" />
      <circle cx="58" cy="28" r="19" />
      <path d="M41 20 q-11 0 -11 9 t10 8" />
      <circle cx="62" cy="28" r="6" fill="none" strokeWidth="2" />
    </>
  );
}
