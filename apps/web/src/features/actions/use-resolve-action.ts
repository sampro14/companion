import { useMutation, useQueryClient } from "@tanstack/react-query";

import { api, unwrap, type Message } from "@/lib/api/client";
import { queryKeys } from "@/lib/query-keys";

export type Verb = "approve" | "reject" | "undo";

export function useResolveAction(actionId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (verb: Verb) =>
      unwrap(
        api.POST(`/v1/actions/{action_id}/${verb}`, {
          params: { path: { action_id: actionId } },
        }),
      ),
    onSuccess: (action) => {
      queryClient.setQueryData<Message[]>(queryKeys.messages, (messages) =>
        messages?.map((m) => (m.action?.id === action.id ? { ...m, action } : m)),
      );
      return queryClient.invalidateQueries({ queryKey: queryKeys.planner });
    },
    // The action may have been settled in another tab, so show its real state.
    onError: () => queryClient.invalidateQueries({ queryKey: queryKeys.messages }),
  });
}
