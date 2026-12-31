"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { Notice } from "@/components/notice";
import { api, unwrap } from "@/lib/api/client";
import { queryKeys } from "@/lib/query-keys";

/** Connect or disconnect Google Calendar. Shows nothing if this server doesn't offer it. */
export function GoogleCalendar() {
  const queryClient = useQueryClient();
  const { data } = useQuery({
    queryKey: queryKeys.google,
    queryFn: () => unwrap(api.GET("/v1/google")),
    refetchInterval: ({ state }) => (state.data?.status === "connected" ? 60_000 : false),
  });
  const disconnect = useMutation({
    mutationFn: () => unwrap(api.DELETE("/v1/google")),
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.google }),
        queryClient.invalidateQueries({ queryKey: queryKeys.planner }),
      ]),
  });

  if (!data || data.status === "unavailable") return null;

  if (data.status === "connected") {
    return (
      <div className="mt-2 flex items-center justify-between gap-3 text-muted">
        <p>{data.last_synced_at ? "Synced with Google Calendar" : "Loading your events…"}</p>
        <button
          type="button"
          className="min-h-11 underline"
          disabled={disconnect.isPending}
          onClick={() => disconnect.mutate()}
        >
          Disconnect
        </button>
      </div>
    );
  }

  const expired = data.status === "needs_reconnect";
  return (
    // A real form, because the browser has to leave for Google's sign-in page.
    <form method="post" action="/api/v1/google/connect" className="mt-2">
      <button type="submit" className="button-quiet">
        {expired ? "Reconnect Google Calendar" : "Connect Google Calendar"}
      </button>
      <p className="mt-1.5 text-muted">
        {expired
          ? "Google ended our access. Approved changes are waiting to be saved."
          : "Replaces the sample events. Upcoming titles and times may be sent to the assistant's language model."}
      </p>
    </form>
  );
}

/** Explains a failed sign-in after Google sends the visitor back. Render on the client only. */
export function GoogleSignInResult() {
  const [failed, setFailed] = useState(
    () => new URLSearchParams(window.location.search).get("google") === "failed",
  );
  useEffect(() => {
    if (window.location.search) window.history.replaceState(null, "", window.location.pathname);
  }, []);

  if (!failed) return null;
  return (
    <div className="px-4 pt-4 md:px-8">
      <Notice actionLabel="Close" onAction={() => setFailed(false)}>
        Google Calendar wasn&apos;t connected. Try again and allow access to your events.
      </Notice>
    </div>
  );
}
