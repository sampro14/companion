"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import { queryKeys } from "@/lib/query-keys";

import {
  disablePush,
  enablePush,
  getSubscription,
  isPushSupported,
  registerSubscription,
} from "./push";

export function NotificationToggle() {
  const queryClient = useQueryClient();
  const { data } = useQuery({
    queryKey: queryKeys.push,
    queryFn: async () => {
      if (!isPushSupported()) return null;
      const { public_key } = await unwrap(api.GET("/v1/push"));
      if (!public_key) return null;
      const subscription = await getSubscription();
      if (subscription) await registerSubscription(subscription);
      return { publicKey: public_key, enabled: subscription !== null };
    },
  });
  const toggle = useMutation({
    mutationFn: async () => {
      if (data) await (data.enabled ? disablePush() : enablePush(data.publicKey));
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: queryKeys.push }),
  });

  // Unsupported browser, or a server without push keys. Reminders still show as due here.
  if (!data) return null;
  return (
    <div className="mt-2">
      <button
        type="button"
        className="button-quiet"
        disabled={toggle.isPending}
        onClick={() => toggle.mutate()}
      >
        {data.enabled ? "Turn off notifications" : "Notify me on this device"}
      </button>
      {toggle.error && (
        <p role="alert" className="mt-1.5 text-danger">
          {toggle.error.message}
        </p>
      )}
    </div>
  );
}
