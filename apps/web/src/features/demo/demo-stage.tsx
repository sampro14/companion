"use client";

import { useEffect } from "react";

import { describe } from "@/features/actions/describe";
import { useMessages } from "@/features/chat/use-chat";
import { isInUse } from "@/features/devices/device";
import { useDevices, useDeviceState } from "@/features/devices/devices-provider";
import { TouchSurface } from "@/features/devices/touch-surface";
import { usePlanner } from "@/features/planner/use-planner";
import { useVoice } from "@/features/voice/voice-provider";
import { VoiceStatus } from "@/features/voice/voice-status";

import { Lens } from "./lens";
import { playDemo, SCENES } from "./play-demo";
import { SoundWave } from "./sound-wave";
import { TurnSteps } from "./turn-steps";
import { Wearer } from "./wearer";

type Props = {
  timeZone: string;
  isPlaying: boolean;
  onPlay: (isFresh: boolean) => void;
  onStop: () => void;
};

export function DemoStage({ timeZone, isPlaying, onPlay, onStop }: Props) {
  const { devices } = useDevices();
  const [earbuds, glasses] = devices;
  const earbudsOn = isInUse(useDeviceState(earbuds));
  const glassesOn = isInUse(useDeviceState(glasses));
  const messages = useMessages();
  const planner = usePlanner();
  const voice = useVoice();
  const { session, cue, getLevel, isAvailable, phase, caption, action, progress } = voice;

  // The session keeps the message as it first arrived; the list has what became of it.
  const message = messages.data?.find((m) => m.id === voice.message?.id) ?? voice.message;
  const saved = messages.data
    ?.flatMap((m) => m.actions)
    .filter((a) => a.status === "executed")
    .map((a) => ({ id: a.id, ...describe(a.payload, timeZone) }));
  const isReady = messages.isSuccess && planner.isSuccess && isAvailable !== undefined;
  const isFresh =
    messages.data?.length === 0 && !planner.data?.events.some((e) => e.sync_state !== "local");

  useEffect(() => {
    if (!isPlaying || !isReady) return;
    // Nothing can be tapped any more, so the demo would wait for ever.
    if (!earbudsOn) return onStop();
    const controller = new AbortController();
    const tap = () => {
      earbuds.press();
      earbuds.release();
    };
    void playDemo({ scenes: SCENES, session, cue, tap, signal: controller.signal }).then(() => {
      if (!controller.signal.aborted) onStop();
    });
    return () => {
      controller.abort();
      // Already idle if a turn failed, and then its explanation should stay.
      if (session.getState().phase !== "idle") session.dispose();
    };
  }, [isPlaying, isReady, earbudsOn, earbuds, session, cue, onStop]);

  return (
    <main className="grid min-h-0 flex-1 lg:grid-cols-[2fr_3fr]">
      <section
        aria-label="The wearer"
        className="flex min-h-0 flex-col gap-3 overflow-y-auto border-line px-4 py-5 md:px-8 lg:border-r"
      >
        <div className="min-h-0 flex-1">
          <Wearer phase={phase} earbudsOn={earbudsOn} glassesOn={glassesOn} />
        </div>
        <SoundWave getLevel={getLevel} isActive={phase === "listening"} />
        <div className="min-h-14 text-lg">
          <VoiceStatus />
        </div>
        <div className="grid grid-cols-2 gap-3">
          {devices.map((device) => (
            <TouchSurface key={device.id} device={device} />
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-3">
          {isPlaying ? (
            <button type="button" className="button-quiet" onClick={onStop}>
              Stop the demo
            </button>
          ) : (
            <button
              type="button"
              className="button-primary"
              disabled={!isReady || phase !== "idle" || !earbudsOn}
              onClick={() => onPlay(isFresh)}
            >
              Play demo
            </button>
          )}
          <p id="gesture-help" className="min-w-48 flex-1 text-muted">
            {isPlaying
              ? "Recorded speech and automatic taps. The answers are live."
              : "The devices are simulated. Turn your sound on."}
          </p>
        </div>
      </section>

      <div className="flex min-h-0 flex-col gap-5 overflow-y-auto px-4 py-5 md:px-8">
        <Lens
          phase={phase}
          action={action}
          progress={progress}
          caption={caption}
          isOn={glassesOn}
          timeZone={timeZone}
        />
        <TurnSteps phase={phase} caption={caption} message={message} timeZone={timeZone} />
        <section aria-label="Saved with your approval" className="border-t border-line pt-4">
          <h2 className="font-display text-lg font-semibold">Saved with your approval</h2>
          {saved?.length ? (
            <ul className="mt-1 grid gap-x-6 sm:grid-cols-2">
              {saved.map(({ id, title, details }) => (
                <li key={id} className="py-1">
                  <span className="font-medium wrap-anywhere">{title}</span>
                  <span className="block text-muted">
                    {details.map((detail) => detail.value).join(", ")}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-1 text-muted">Nothing yet. Only what you approve appears here.</p>
          )}
        </section>
      </div>
    </main>
  );
}
