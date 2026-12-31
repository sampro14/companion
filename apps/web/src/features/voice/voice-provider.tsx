"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createContext,
  useContext,
  useEffect,
  useState,
  useSyncExternalStore,
  type ReactNode,
} from "react";

import { describe } from "@/features/actions/describe";
import { resolveAction } from "@/features/actions/use-resolve-action";
import { addMessage } from "@/features/chat/use-chat";
import { isInUse } from "@/features/devices/device";
import { useDevices } from "@/features/devices/devices-provider";
import { api, unwrap } from "@/lib/api/client";
import { queryKeys } from "@/lib/query-keys";

import { startRecording } from "./recorder";
import { speak } from "./speaker";
import { VoiceSession } from "./voice-session";

const VoiceContext = createContext<{ session: VoiceSession; isAvailable?: boolean } | null>(null);

/** Connects the wearables to the assistant. */
export function VoiceProvider({ timeZone, children }: { timeZone: string; children: ReactNode }) {
  const { devices } = useDevices();
  const queryClient = useQueryClient();
  const { data } = useQuery({
    queryKey: queryKeys.voice,
    queryFn: () => unwrap(api.GET("/v1/messages/voice")),
    staleTime: Infinity,
  });
  const isAvailable = data?.available;

  const [session] = useState(
    () =>
      new VoiceSession({
        record: startRecording,
        speak,
        async send(audio) {
          const form = new FormData();
          form.set("client_id", crypto.randomUUID());
          form.set("audio", audio, "speech.wav");
          const message = await unwrap(
            api.POST("/v1/messages/voice", {
              // The generated type describes the fields; the browser must encode the form.
              body: { client_id: "", audio: "" },
              bodySerializer: () => form,
            }),
          );
          if (message.text) addMessage(queryClient, message);
          return message;
        },
        resolve: (action, verb) => resolveAction(queryClient, action.id, verb),
        readOut(action) {
          const { label, title, details } = describe(action.payload, timeZone);
          return [`${label}: ${title}`, ...details.map((d) => `${d.term}: ${d.value}`)].join(". ");
        },
        readResult(action) {
          if (action.status === "executed") return describe(action.payload, timeZone).done;
          if (action.status === "rejected") return "Dismissed";
          return `That didn't work. ${action.failure_reason ?? ""}`.trim();
        },
      }),
  );

  useEffect(() => {
    if (!isAvailable) return;
    const unsubscribes = devices.flatMap((device) => [
      device.onEvent((event) => {
        if (event.type === "gesture") session.onGesture(device.id, event.gesture);
      }),
      device.onStateChange(() => {
        if (!isInUse(device.getState())) session.onDeviceLost(device.id);
      }),
    ]);
    return () => {
      unsubscribes.forEach((unsubscribe) => unsubscribe());
      session.dispose();
    };
  }, [devices, isAvailable, session]);

  return <VoiceContext value={{ session, isAvailable }}>{children}</VoiceContext>;
}

export function useVoice() {
  const context = useContext(VoiceContext);
  if (!context) throw new Error("useVoice needs a VoiceProvider above it");
  const { session, isAvailable } = context;
  const state = useSyncExternalStore(session.subscribe, session.getState, session.getState);
  return { ...state, isAvailable };
}
