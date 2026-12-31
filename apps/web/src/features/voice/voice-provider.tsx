"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createContext,
  useContext,
  useEffect,
  useMemo,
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

/** A recorded request. The words are used only if this server has no speech model. */
export type Clip = { src: string; words: string };

type VoiceContextValue = {
  session: VoiceSession;
  isAvailable?: boolean;
  /** Use a recording instead of the microphone for the next request. */
  cue: (clip: Clip | null) => void;
  /** How loud the speaker is right now, for drawing. It changes too often to be state. */
  getLevel: () => number;
};

const VoiceContext = createContext<VoiceContextValue | null>(null);

/** Where the next request's sound comes from, and how loud it is. Not state: nothing redraws. */
function createSoundSource() {
  let level = 0;
  let cued: Clip | null = null;
  let playing: Clip | null = null;
  return {
    cue: (clip: Clip | null) => void (cued = clip),
    hasCue: () => cued !== null,
    getClip: () => playing,
    getLevel: () => level,
    record() {
      playing = cued;
      cued = null;
      return startRecording({ clip: playing?.src, onLevel: (value) => (level = value) });
    },
  };
}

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

  const [source] = useState(createSoundSource);
  const [session] = useState(
    () =>
      new VoiceSession({
        record: source.record,
        speak,
        async send(audio) {
          const clip = source.getClip();
          const voice = queryClient.getQueryData<{ available: boolean }>(queryKeys.voice);
          if (clip && !voice?.available) {
            const body = { client_id: crypto.randomUUID(), text: clip.words };
            const message = await unwrap(api.POST("/v1/messages", { body }));
            addMessage(queryClient, message);
            return message;
          }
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
    if (isAvailable === undefined) return;
    const unsubscribes = devices.flatMap((device) => [
      device.onEvent((event) => {
        if (event.type !== "gesture") return;
        const canStart = isAvailable || source.hasCue();
        if (canStart || session.getState().phase !== "idle") {
          session.onGesture(device.id, event.gesture);
        }
      }),
      device.onStateChange(() => {
        if (!isInUse(device.getState())) session.onDeviceLost(device.id);
      }),
    ]);
    return () => {
      unsubscribes.forEach((unsubscribe) => unsubscribe());
      session.dispose();
    };
  }, [devices, isAvailable, session, source]);

  const value = useMemo(
    () => ({ session, isAvailable, cue: source.cue, getLevel: source.getLevel }),
    [session, isAvailable, source],
  );
  return <VoiceContext value={value}>{children}</VoiceContext>;
}

export function useVoice() {
  const context = useContext(VoiceContext);
  if (!context) throw new Error("useVoice needs a VoiceProvider above it");
  const { session, isAvailable, cue, getLevel } = context;
  const state = useSyncExternalStore(session.subscribe, session.getState, session.getState);
  return { ...state, session, isAvailable, cue, getLevel };
}
