"use client";

import type { ReactNode } from "react";

import { Notice } from "@/components/notice";
import { GoogleCalendar } from "@/features/google/google-calendar";
import { NotificationToggle } from "@/features/notifications/notification-toggle";
import type { Planner as PlannerData } from "@/lib/api/client";
import { formatDate, formatDateTime } from "@/lib/format";

import { useFinishReminder, usePlanner } from "./use-planner";

const SYNC_NOTE: Record<PlannerData["events"][number]["sync_state"], string | null> = {
  local: null,
  synced: null,
  pending: "Saving to Google…",
  failed: "Google didn't accept your last change",
};

export function Planner({ timeZone }: { timeZone: string }) {
  const { data, error, refetch } = usePlanner();
  const finish = useFinishReminder();

  // Keep showing the last good data if a background refresh fails.
  if (error && !data) {
    return (
      <Notice actionLabel="Reload" onAction={() => refetch()}>
        {error.message}
      </Notice>
    );
  }
  if (!data) return <p className="text-muted">Loading your planner…</p>;

  return (
    <div className="flex flex-col gap-7">
      <Group title="Calendar" empty="No events." footer={<GoogleCalendar />}>
        {data.events.map((event) => (
          <Item key={event.id} title={event.title}>
            {formatDateTime(event.starts_at, timeZone)}
            {SYNC_NOTE[event.sync_state] && (
              <span className={`block ${event.sync_state === "failed" ? "text-danger" : ""}`}>
                {SYNC_NOTE[event.sync_state]}
              </span>
            )}
          </Item>
        ))}
      </Group>
      <Group title="Tasks" empty="Approved tasks appear here.">
        {data.tasks.map((task) => (
          <Item key={task.id} title={task.title}>
            {task.due_on ? `Due ${formatDate(task.due_on)}` : "No date"}
          </Item>
        ))}
      </Group>
      <Group
        title="Reminders"
        empty="Approved reminders appear here."
        footer={<NotificationToggle />}
      >
        {data.reminders.map((reminder) => (
          <Item key={reminder.id} title={reminder.title}>
            <span className="flex items-center justify-between gap-3">
              <span>
                {formatDateTime(reminder.remind_at, timeZone)}
                {reminder.is_due && <span className="block font-semibold text-ink">Due now</span>}
              </span>
              {reminder.is_due && (
                <button
                  type="button"
                  className="min-h-11 rounded-xl bg-waiting px-4 font-semibold text-on-waiting"
                  aria-label={`Mark “${reminder.title}” as done`}
                  disabled={finish.isPending}
                  onClick={() => finish.mutate(reminder.id)}
                >
                  Done
                </button>
              )}
            </span>
          </Item>
        ))}
      </Group>
      <Group title="Drafts" empty="Drafts are saved here, never sent.">
        {data.drafts.map((draft) => (
          <Item key={draft.id} title={draft.body}>
            To {draft.recipient}
          </Item>
        ))}
      </Group>
    </div>
  );
}

function Group({
  title,
  empty,
  footer,
  children,
}: {
  title: string;
  empty: string;
  footer?: ReactNode;
  children: ReactNode[];
}) {
  return (
    <section aria-label={title}>
      <h2 className="font-display text-lg font-semibold">{title}</h2>
      {children.length > 0 ? (
        <ul className="mt-1 divide-y divide-line">{children}</ul>
      ) : (
        <p className="mt-1 text-muted">{empty}</p>
      )}
      {footer}
    </section>
  );
}

function Item({ title, children }: { title: string; children: ReactNode }) {
  return (
    <li className="py-2">
      <p className="font-medium wrap-anywhere">{title}</p>
      <div className="text-muted">{children}</div>
    </li>
  );
}
