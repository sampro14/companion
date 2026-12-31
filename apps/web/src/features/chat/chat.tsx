"use client";

import { useEffect, useRef } from "react";

import { Notice } from "@/components/notice";
import { ActionCard } from "@/features/actions/action-card";
import { VoiceStatus } from "@/features/voice/voice-status";

import { Composer } from "./composer";
import { useMessages, useSendMessage } from "./use-chat";

const EXAMPLES = [
  "Ravi ko Friday tak proposal bhejna hai",
  "Move the call with Ravi to Monday at 4",
  "kal shaam 6 baje bijli ka bill bharne ki yaad dilana",
];

export function Chat({ timeZone }: { timeZone: string }) {
  const messages = useMessages();
  const send = useSendMessage();
  const endRef = useRef<HTMLDivElement>(null);

  const count = messages.data?.length ?? 0;
  useEffect(() => {
    if (count > 0 || send.isPending) endRef.current?.scrollIntoView({ block: "end" });
  }, [count, send.isPending]);

  const sendText = (text: string) => send.mutate({ client_id: crypto.randomUUID(), text });
  const unsent = send.isPending || send.isError ? send.variables : undefined;

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="min-h-0 flex-1 overflow-y-auto px-4 py-6 md:px-8">
        <div className="mx-auto max-w-2xl">
          {messages.isError && (
            <Notice actionLabel="Reload" onAction={() => messages.refetch()}>
              {messages.error.message}
            </Notice>
          )}

          {messages.isSuccess && count === 0 && !unsent && (
            <div className="py-6">
              <h1 className="font-display text-3xl leading-tight font-semibold text-balance md:text-4xl">
                Say what you promised. Approve what happens next.
              </h1>
              <p className="mt-3 max-w-prose text-muted">
                Write in English or Hinglish. You&apos;ll see exactly what would change before
                anything does.
              </p>
              <ul className="mt-6 flex flex-col items-start gap-2">
                {EXAMPLES.map((example) => (
                  <li key={example}>
                    <button
                      type="button"
                      className="button-quiet text-left"
                      onClick={() => sendText(example)}
                    >
                      {example}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}

          <ol aria-live="polite" aria-label="Conversation" className="flex flex-col gap-6">
            {messages.data?.map((message) => (
              <li key={message.id} className="flex flex-col gap-3">
                <UserText>{message.text}</UserText>
                <p className="max-w-prose wrap-anywhere whitespace-pre-line">{message.reply}</p>
                {message.action && <ActionCard action={message.action} timeZone={timeZone} />}
              </li>
            ))}
            {unsent && (
              <li className="flex flex-col gap-3">
                <UserText>{unsent.text}</UserText>
                {send.isPending ? (
                  <p className="text-muted">Thinking…</p>
                ) : (
                  <Notice actionLabel="Send again" onAction={() => send.mutate(unsent)}>
                    {send.error?.message}
                  </Notice>
                )}
              </li>
            )}
          </ol>
          <div ref={endRef} />
        </div>
      </div>

      <div className="border-t border-line px-4 py-3 md:px-8">
        <div className="mx-auto flex max-w-2xl flex-col gap-3">
          <VoiceStatus hideWhenIdle />
          <Composer disabled={send.isPending || !messages.isSuccess} onSend={sendText} />
        </div>
      </div>
    </div>
  );
}

function UserText({ children }: { children: string }) {
  return (
    <p className="max-w-[85%] self-end rounded-2xl rounded-br-sm bg-bubble px-4 py-2 wrap-anywhere whitespace-pre-line">
      {children}
    </p>
  );
}
