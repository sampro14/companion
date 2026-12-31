import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import { queryKeys } from "@/lib/query-keys";

const IDLE_POLL_MS = 30_000;
const SAVING_POLL_MS = 3_000;

/** Polls so that due reminders and Google changes appear without a reload. */
export function usePlanner() {
  return useQuery({
    queryKey: queryKeys.planner,
    queryFn: () => unwrap(api.GET("/v1/planner")),
    refetchInterval: ({ state }) =>
      state.data?.events.some((event) => event.sync_state === "pending")
        ? SAVING_POLL_MS
        : IDLE_POLL_MS,
  });
}

export function useFinishReminder() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (reminderId: string) =>
      unwrap(
        api.POST("/v1/planner/reminders/{reminder_id}/done", {
          params: { path: { reminder_id: reminderId } },
        }),
      ),
    onSettled: () => queryClient.invalidateQueries({ queryKey: queryKeys.planner }),
  });
}
