"use client";

import type { Action } from "@/lib/api/client";

import { describe } from "./describe";
import { useResolveAction } from "./use-resolve-action";

const SETTLED_LABEL: Record<Exclude<Action["status"], "pending" | "executed">, string> = {
  rejected: "Dismissed",
  expired: "Expired without approval",
  failed: "Couldn't be done",
  undone: "Undone",
};

export function ActionCard({ action, timeZone }: { action: Action; timeZone: string }) {
  const { mutate, isPending, error } = useResolveAction(action.id);
  const { label, done, title, details } = describe(action.payload, timeZone);
  const { status } = action;

  const heading =
    status === "pending" ? label : status === "executed" ? done : SETTLED_LABEL[status];
  const tone =
    status === "pending"
      ? "border-waiting bg-surface"
      : status === "executed"
        ? "border-accent bg-surface"
        : "border-line bg-transparent text-muted";

  return (
    <section
      aria-label={`${heading}: ${title}`}
      data-status={status}
      className={`max-w-md rounded-xl border-2 ${tone}`}
    >
      <header className="flex items-baseline justify-between gap-3 px-4 pt-3">
        <h3 className={status === "executed" ? "font-semibold text-accent" : "font-semibold"}>
          {heading}
        </h3>
        {status === "pending" && (
          <span className="rounded-full bg-waiting px-2.5 text-sm font-semibold text-on-waiting">
            Needs approval
          </span>
        )}
      </header>

      <div className="px-4 pt-1 pb-3">
        <p className="text-lg leading-snug font-medium wrap-anywhere">{title}</p>
        <dl className="mt-1.5 grid grid-cols-[auto_1fr] gap-x-4 text-muted">
          {details.map(({ term, value }) => (
            <div key={term} className="contents">
              <dt>{term}</dt>
              <dd className="text-ink wrap-anywhere">{value}</dd>
            </div>
          ))}
        </dl>
        {action.failure_reason && <p className="mt-2 text-danger">{action.failure_reason}</p>}
        {error && (
          <p role="alert" className="mt-2 text-danger">
            {error.message}
          </p>
        )}
      </div>

      {status === "pending" && (
        <footer className="flex gap-2 px-4 pb-4">
          <button
            type="button"
            className="button-primary flex-1"
            disabled={isPending}
            onClick={() => mutate("approve")}
          >
            Approve
          </button>
          <button
            type="button"
            className="button-quiet"
            disabled={isPending}
            onClick={() => mutate("reject")}
          >
            Dismiss
          </button>
        </footer>
      )}
      {status === "executed" && (
        <footer className="px-4 pb-4">
          <button
            type="button"
            className="button-quiet"
            disabled={isPending}
            onClick={() => mutate("undo")}
          >
            Undo
          </button>
        </footer>
      )}
    </section>
  );
}
