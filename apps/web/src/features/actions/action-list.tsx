"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";

import type { Action } from "@/lib/api/client";

import { ActionCard } from "./action-card";
import { resolveAction } from "./use-resolve-action";

/** Everything proposed in answer to one message. */
export function ActionList({ actions, timeZone }: { actions: Action[]; timeZone: string }) {
  const queryClient = useQueryClient();
  const pending = actions.filter((action) => action.status === "pending");
  const approveAll = useMutation({
    async mutationFn() {
      // One at a time and in order: each approval is still checked and logged separately.
      for (const action of pending) await resolveAction(queryClient, action.id, "approve");
    },
  });

  return (
    // Disabling the group also disables the buttons on each card.
    <fieldset disabled={approveAll.isPending} className="flex min-w-0 flex-col gap-3">
      <legend className="sr-only">Proposals</legend>
      {actions.map((action) => (
        <ActionCard key={action.id} action={action} timeZone={timeZone} />
      ))}
      {(pending.length > 1 || approveAll.isPending) && (
        <button
          type="button"
          className="button-quiet self-start"
          onClick={() => approveAll.mutate()}
        >
          {approveAll.isPending ? "Approving…" : `Approve all ${pending.length}`}
        </button>
      )}
      {approveAll.isError && (
        <p role="alert" className="text-danger">
          {approveAll.error.message}
        </p>
      )}
    </fieldset>
  );
}
