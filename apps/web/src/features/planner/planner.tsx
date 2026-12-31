"use client";

import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { Notice } from "@/components/notice";
import { api, unwrap } from "@/lib/api/client";
import { formatDate, formatDateTime } from "@/lib/format";
import { queryKeys } from "@/lib/query-keys";

export function Planner({ timeZone }: { timeZone: string }) {
  const { data, error, refetch } = useQuery({
    queryKey: queryKeys.planner,
    queryFn: () => unwrap(api.GET("/v1/planner")),
  });

  if (error) {
    return (
      <Notice actionLabel="Reload" onAction={() => refetch()}>
        {error.message}
      </Notice>
    );
  }
  if (!data) return <p className="text-muted">Loading your planner…</p>;

  return (
    <div className="flex flex-col gap-7">
      <Group title="Calendar" empty="No events.">
        {data.events.map((event) => (
          <Item key={event.id} title={event.title}>
            {formatDateTime(event.starts_at, timeZone)}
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
      <Group title="Reminders" empty="Approved reminders appear here.">
        {data.reminders.map((reminder) => (
          <Item key={reminder.id} title={reminder.title}>
            {formatDateTime(reminder.remind_at, timeZone)}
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

function Group({ title, empty, children }: { title: string; empty: string; children: ReactNode[] }) {
  return (
    <section aria-label={title}>
      <h2 className="font-display text-lg font-semibold">{title}</h2>
      {children.length > 0 ? (
        <ul className="mt-1 divide-y divide-line">{children}</ul>
      ) : (
        <p className="mt-1 text-muted">{empty}</p>
      )}
    </section>
  );
}

function Item({ title, children }: { title: string; children: ReactNode }) {
  return (
    <li className="py-2">
      <p className="font-medium wrap-anywhere">{title}</p>
      <p className="text-muted">{children}</p>
    </li>
  );
}
