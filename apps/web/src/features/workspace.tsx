"use client";

import { useState } from "react";

import { Notice } from "@/components/notice";
import { Chat } from "@/features/chat/chat";
import { GoogleSignInResult } from "@/features/google/google-calendar";
import { Planner } from "@/features/planner/planner";
import { usePlanner } from "@/features/planner/use-planner";
import { useDeleteSession, useSession } from "@/features/session/use-session";

const VIEWS = ["chat", "planner"] as const;

export function Workspace() {
  const session = useSession();
  const deleteSession = useDeleteSession();
  // Small screens show one view at a time; wide screens always show both.
  const [view, setView] = useState<(typeof VIEWS)[number]>("chat");

  function confirmDelete() {
    if (window.confirm("Delete this demo session and everything in it?")) deleteSession.mutate();
  }

  return (
    <div className="flex h-dvh flex-col">
      <header className="flex items-center justify-between gap-4 border-b border-line px-4 py-2 md:px-8">
        <p className="font-display text-xl font-semibold">Companion</p>
        <nav aria-label="View" className="flex gap-1 lg:hidden">
          {VIEWS.map((name) => (
            <button
              key={name}
              type="button"
              aria-pressed={view === name}
              onClick={() => setView(name)}
              className="min-h-11 rounded-lg px-3 capitalize aria-pressed:bg-bubble aria-pressed:font-semibold"
            >
              {name}
              {name === "planner" && session.data && <DueCount />}
            </button>
          ))}
        </nav>
        <button
          type="button"
          className="min-h-11 text-muted underline-offset-4 hover:underline"
          disabled={!session.data || deleteSession.isPending}
          onClick={confirmDelete}
        >
          Delete my data
        </button>
      </header>

      {(session.error ?? deleteSession.error) && (
        <div className="p-4 md:px-8">
          <Notice actionLabel="Try again" onAction={() => session.refetch()}>
            {(session.error ?? deleteSession.error)?.message}
          </Notice>
        </div>
      )}
      {session.isPending && <p className="p-8 text-muted">Opening your private demo…</p>}

      {session.data && <GoogleSignInResult />}
      {session.data && (
        <div className="grid min-h-0 flex-1 lg:grid-cols-[1fr_22rem]">
          <main className={`min-h-0 lg:block ${view === "chat" ? "" : "hidden"}`}>
            <Chat timeZone={session.data.timezone} />
          </main>
          <aside
            aria-label="Planner"
            className={`min-h-0 overflow-y-auto border-line px-4 py-6 md:px-8 lg:block lg:border-l lg:px-6 ${
              view === "planner" ? "" : "hidden"
            }`}
          >
            <Planner timeZone={session.data.timezone} />
          </aside>
        </div>
      )}
    </div>
  );
}

/** On small screens the planner is hidden, so its tab says when a reminder is due. */
function DueCount() {
  const count = usePlanner().data?.reminders.filter((reminder) => reminder.is_due).length ?? 0;
  if (count === 0) return null;
  return (
    <span className="ml-1.5 rounded-full bg-waiting px-2 text-sm font-semibold text-on-waiting normal-case">
      {count} due
    </span>
  );
}
