"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { Notice } from "@/components/notice";
import { DevicesProvider } from "@/features/devices/devices-provider";
import { useDeleteSession, useSession } from "@/features/session/use-session";
import { VoiceProvider } from "@/features/voice/voice-provider";

import { DemoStage } from "./demo-stage";

const RESTART =
  "The demo starts with a fresh session. This deletes your conversation, planner and any Google " +
  "connection here. Continue?";

export function DemoScreen() {
  const session = useSession();
  const deleteSession = useDeleteSession();
  // Outlives the stage, which is rebuilt when the session is replaced.
  const [playRequested, setPlayRequested] = useState(false);
  const { mutate: reset } = deleteSession;

  const requestPlay = useCallback(
    (isFresh: boolean) => {
      if (isFresh) return setPlayRequested(true);
      if (!window.confirm(RESTART)) return;
      reset(undefined, { onSuccess: () => setPlayRequested(true) });
    },
    [reset],
  );
  const stopPlaying = useCallback(() => setPlayRequested(false), []);
  const error = session.error ?? deleteSession.error;

  return (
    <DevicesProvider>
      <div className="flex min-h-dvh flex-col lg:h-dvh">
        <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-2 md:px-8">
          <p className="font-display text-xl font-semibold">Companion</p>
          <Link href="/" className="flex min-h-11 items-center underline-offset-4 hover:underline">
            Open the app
          </Link>
        </header>
        {error && (
          <div className="p-4 md:px-8">
            <Notice actionLabel="Try again" onAction={() => session.refetch()}>
              {error.message}
            </Notice>
          </div>
        )}
        {session.isPending && <p className="p-8 text-muted">Opening your private demo…</p>}
        {session.data && !deleteSession.isPending && (
          <VoiceProvider timeZone={session.data.timezone}>
            <DemoStage
              timeZone={session.data.timezone}
              isPlaying={playRequested}
              onPlay={requestPlay}
              onStop={stopPlaying}
            />
          </VoiceProvider>
        )}
      </div>
    </DevicesProvider>
  );
}
