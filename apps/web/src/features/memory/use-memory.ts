import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import { queryKeys } from "@/lib/query-keys";

export function useMemory() {
  return useQuery({
    queryKey: queryKeys.memory,
    queryFn: () => unwrap(api.GET("/v1/memory")),
  });
}

/** Change a fact's wording, or delete it by passing null. */
export function useChangeFact(factId: string) {
  const queryClient = useQueryClient();
  const params = { path: { fact_id: factId } };
  return useMutation({
    mutationFn: (text: string | null) =>
      text === null
        ? unwrap(api.DELETE("/v1/memory/{fact_id}", { params }))
        : unwrap(api.PATCH("/v1/memory/{fact_id}", { params, body: { text } })),
    onSettled: () => queryClient.invalidateQueries({ queryKey: queryKeys.memory }),
  });
}
