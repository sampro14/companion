import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";

import { api, unwrap, type Message } from "@/lib/api/client";
import { queryKeys } from "@/lib/query-keys";

export type Outgoing = { client_id: string; text: string };

export function useMessages() {
  return useQuery({
    queryKey: queryKeys.messages,
    queryFn: () => unwrap(api.GET("/v1/messages")),
  });
}

/** Retrying with the same client_id is safe: the server returns the first result. */
export function useSendMessage() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: Outgoing) => unwrap(api.POST("/v1/messages", { body })),
    onSuccess: (message) => addMessage(queryClient, message),
  });
}

export function addMessage(queryClient: QueryClient, message: Message) {
  queryClient.setQueryData<Message[]>(queryKeys.messages, (messages = []) => [
    ...messages.filter((m) => m.id !== message.id),
    message,
  ]);
}
