"use client";

import Link from "next/link";
import { useState } from "react";

import { Notice } from "@/components/notice";
import { Chat } from "@/features/chat/chat";
import { DevicesPanel } from "@/features/devices/devices-panel";
import { DevicesProvider } from "@/features/devices/devices-provider";
import { GoogleSignInResult } from "@/features/google/google-calendar";
import { Memory } from "@/features/memory/memory";
import { Planner } from "@/features/planner/planner";
import { usePlanner } from "@/features/planner/use-planner";
import { VoiceProvider } from "@/features/voice/voice-provider";
import { useDeleteSession, useSession } from "@/features/session/use-session";

const PANELS = ["planner", "devices"] as const;
const VIEWS = ["chat", ...PANELS] as const;
type Panel = (typeof PANELS)[number];

export function Workspace() {
  const session = useSession();
  const deleteSession = useDeleteSession();
  // Small screens show the chat or a panel; wide screens show the chat beside a panel.
  const [panel, setPanel] = useState<Panel>("planner");
  const [isChatOpen, setChatOpen] = useState(true);

  function open(view: (typeof VIEWS)[number]) {
    setChatOpen(view === "chat");
    if (view !== "chat") setPanel(view);
  }

  function confirmDelete() {
    if (window.confirm("Delete this demo session and everything in it?")) deleteSession.mutate();
  }

  return (
    <DevicesProvider>
      <div className="flex h-dvh flex-col">
        <header className="flex items-center justify-between gap-2 border-b border-line px-4 py-2 md:px-8">
          <p className="font-display text-xl font-semibold">Companion</p>
          <nav aria-label="View" className="flex sm:gap-1 lg:hidden">
            {VIEWS.map((name) => (
              <button
                key={name}
                type="button"
                aria-pressed={name === "chat" ? isChatOpen : !isChatOpen && panel === name}
                onClick={() => open(name)}
                className="min-h-11 rounded-lg px-1.5 min-[24rem]:px-2 sm:px-3 capitalize aria-pressed:bg-bubble aria-pressed:font-semibold"
              >
                {name}
                {name === "planner" && session.data && <DueCount />}
              </button>
            ))}
          </nav>
          <Link
            href="/demo"
            className="ml-auto flex min-h-11 items-center px-2 underline-offset-4 hover:underline max-sm:hidden"
          >
            Watch the demo
          </Link>
          <button
            type="button"
            className="min-h-11 text-muted underline-offset-4 hover:underline"
            disabled={!session.data || deleteSession.isPending}
            onClick={confirmDelete}
          >
            Delete<span className="max-sm:sr-only"> my data</span>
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
          <VoiceProvider timeZone={session.data.timezone}>
            <div className="grid min-h-0 flex-1 lg:grid-cols-[1fr_22rem]">
              <main className={`min-h-0 lg:block ${isChatOpen ? "" : "hidden"}`}>
                <Chat timeZone={session.data.timezone} />
              </main>
              <aside
                aria-label="Side panel"
                className={`min-h-0 overflow-y-auto border-line px-4 py-6 md:px-8 lg:block lg:border-l lg:px-6 ${
                  isChatOpen ? "hidden" : ""
                }`}
              >
                <nav aria-label="Side panel" className="-mt-2 mb-4 hidden gap-1 lg:flex">
                  {PANELS.map((name) => (
                    <button
                      key={name}
                      type="button"
                      aria-pressed={panel === name}
                      onClick={() => setPanel(name)}
                      className="min-h-11 rounded-lg px-3 capitalize aria-pressed:bg-bubble aria-pressed:font-semibold"
                    >
                      {name}
                    </button>
                  ))}
                </nav>
                {panel === "planner" ? (
                  <div className="flex flex-col gap-7">
                    <Planner timeZone={session.data.timezone} />
                    <Memory timeZone={session.data.timezone} />
                  </div>
                ) : (
                  <DevicesPanel />
                )}
              </aside>
            </div>
          </VoiceProvider>
        )}
      </div>
    </DevicesProvider>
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
