import type { ReactNode } from "react";

import { describe } from "@/features/actions/describe";
import type { VoiceState } from "@/features/voice/voice-session";
import type { Action, Message } from "@/lib/api/client";

const STATUS: Record<Action["status"], string> = {
  pending: "Waiting",
  executed: "Approved",
  rejected: "Dismissed",
  expired: "Expired",
  failed: "Couldn't be done",
  undone: "Undone",
};

type Props = {
  phase: VoiceState["phase"];
  caption: string | null;
  message: Message | null;
  timeZone: string;
};

/** One request from speech to answer, filled in as it happens. */
export function TurnSteps({ phase, caption, message, timeZone }: Props) {
  const isHearing = phase === "starting" || phase === "listening";
  const isThinking = phase === "thinking";
  return (
    <ol aria-label="How this request was handled" className="flex flex-col gap-3">
      <Stage title="Heard" isActive={isHearing} isDone={!!message}>
        {message ? message.text && `“${message.text}”` : isHearing && "Listening…"}
      </Stage>
      <Stage title="Found" isActive={isThinking} isDone={!!message}>
        {message
          ? message.steps.length > 0
            ? message.steps.map((step, index) => (
                <span key={index} className={`block ${step.important ? "font-semibold" : ""}`}>
                  {step.text}
                </span>
              ))
            : "Nothing in the way"
          : isThinking && "Understanding the request…"}
      </Stage>
      <Stage title="Captured" isActive={phase === "awaiting_approval"} isDone={!!message}>
        {message &&
          (message.actions.length > 0
            ? message.actions.map((action) => {
                const { label, title, details } = describe(action.payload, timeZone);
                return (
                  <span key={action.id} className="flex items-baseline justify-between gap-3">
                    <span className="min-w-0 wrap-anywhere">
                      {label}: <strong className="font-semibold">{title}</strong>
                      <span className="text-muted">
                        {" "}
                        {details.map((detail) => detail.value).join(", ")}
                      </span>
                    </span>
                    <span
                      className={`shrink-0 rounded-full px-2.5 text-sm font-semibold ${
                        action.status === "pending"
                          ? "bg-waiting text-on-waiting"
                          : action.status === "executed"
                            ? "bg-accent text-on-accent"
                            : "bg-bubble"
                      }`}
                    >
                      {STATUS[action.status]}
                    </span>
                  </span>
                );
              })
            : "Nothing to save")}
      </Stage>
      <Stage
        title="Said"
        isActive={phase === "speaking" || phase === "reading"}
        isDone={!!caption && phase === "idle"}
      >
        {caption}
      </Stage>
    </ol>
  );
}

function Stage({
  title,
  isActive,
  isDone,
  children,
}: {
  title: string;
  isActive: boolean;
  isDone: boolean;
  children: ReactNode;
}) {
  return (
    <li
      aria-current={isActive ? "step" : undefined}
      className={`grid min-h-9 grid-cols-[5.5rem_1fr] gap-3 border-l-4 pl-3 ${
        isActive ? "border-accent" : isDone ? "border-line-strong" : "border-line"
      }`}
    >
      <span className={`font-semibold ${isActive ? "text-accent" : "text-muted"}`}>{title}</span>
      <div className="min-w-0 wrap-anywhere">{children}</div>
    </li>
  );
}
