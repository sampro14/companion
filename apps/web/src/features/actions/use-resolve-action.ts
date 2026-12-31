import { useMutation, useQueryClient, type QueryClient } from "@tanstack/react-query";

import { api, unwrap, type Message } from "@/lib/api/client";
import { queryKeys } from "@/lib/query-keys";

export type Verb = "approve" | "reject" | "undo";

/** Settle an action and refresh what it affects. Used by both the card and the wearables. */
export async function resolveAction(queryClient: QueryClient, actionId: string, verb: Verb) {
  try {
    const action = await unwrap(
      api.POST(`/v1/actions/{action_id}/${verb}`, { params: { path: { action_id: actionId } } }),
    );
    queryClient.setQueryData<Message[]>(queryKeys.messages, (messages) =>
      messages?.map((message) => ({
        ...message,
        actions: message.actions.map((a) => (a.id === action.id ? action : a)),
      })),
    );
    void queryClient.invalidateQueries({ queryKey: queryKeys.planner });
    void queryClient.invalidateQueries({ queryKey: queryKeys.memory });
    return action;
  } catch (error) {
    // The action may have been settled in another tab, so show its real state.
    void queryClient.invalidateQueries({ queryKey: queryKeys.messages });
    throw error;
  }
}

export function useResolveAction(actionId: string) {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn: (verb: Verb) => resolveAction(queryClient, actionId, verb) });
}
