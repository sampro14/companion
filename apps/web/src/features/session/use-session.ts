import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import { queryKeys } from "@/lib/query-keys";

/** Start or resume the visitor's private sandbox. Safe to call repeatedly. */
export function useSession() {
  return useQuery({
    queryKey: queryKeys.session,
    queryFn: () =>
      unwrap(
        api.POST("/v1/session", {
          body: { timezone: Intl.DateTimeFormat().resolvedOptions().timeZone },
        }),
      ),
    staleTime: Infinity,
  });
}

export function useDeleteSession() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => unwrap(api.DELETE("/v1/session")),
    onSuccess: () => queryClient.resetQueries(),
  });
}
