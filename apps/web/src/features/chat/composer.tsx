"use client";

import { useState, type FormEvent, type KeyboardEvent } from "react";

export function Composer({
  disabled,
  onSend,
}: {
  disabled: boolean;
  onSend: (text: string) => void;
}) {
  const [text, setText] = useState("");

  function submit(event?: FormEvent) {
    event?.preventDefault();
    const trimmed = text.trim();
    if (!trimmed || disabled) return;
    onSend(trimmed);
    setText("");
  }

  function onKeyDown(event: KeyboardEvent) {
    // Enter also confirms a word in Hindi and other input methods; don't send then.
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    }
  }

  return (
    <form onSubmit={submit} className="flex items-end gap-2">
      <label htmlFor="message" className="sr-only">
        What did you promise?
      </label>
      <textarea
        id="message"
        rows={1}
        maxLength={1000}
        value={text}
        placeholder="What did you promise?"
        onChange={(event) => setText(event.target.value)}
        onKeyDown={onKeyDown}
        className="field-sizing-content max-h-40 min-h-12 flex-1 resize-none rounded-xl border border-line-strong bg-surface px-4 py-2.5 placeholder:text-muted"
      />
      <button type="submit" className="button-primary min-h-12" disabled={disabled || !text.trim()}>
        Send
      </button>
    </form>
  );
}
